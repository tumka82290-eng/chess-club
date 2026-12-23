"""Печать/экспорт сетки: картинка (PNG) и PDF. Предпросмотр можно показать на экране."""
import asyncio
import os
import struct
import zlib

import flet as ft

import logic

COL_W = 230
INK, PALE = "#111111", "#666666"
RATIO = 2.0  # плотность пикселей картинки (именно float: на устройстве int не принимается)


def _match_box(t: dict, m: dict) -> ft.Control | None:
    if m["phantom"]:
        return None
    names = t["names"]

    def name(pid, dot=None):
        text = ft.Text(names.get(pid, "?") if pid else "—", size=13, color=INK, no_wrap=True,
                       overflow=ft.TextOverflow.ELLIPSIS, expand=True,
                       weight=ft.FontWeight.BOLD if m["done"] and m["winner"] == pid else None)
        if dot is None:
            return text
        return ft.Row([ft.Container(width=11, height=11, border_radius=6, bgcolor=dot,
                                    border=ft.Border.all(1, "#555555")), text], spacing=6)

    if m["bye"]:
        pid = m["winner"]
        note = ("пропуск тура, 1 очко" if t.get("format") == "sw"
                else "без соперника, проходит дальше")
        body = [name(pid), ft.Text(note, size=11, color=PALE)]
    else:
        white, black = ((m["white"], m["b"] if m["white"] == m["a"] else m["a"])
                        if m["white"] else (m["a"], m["b"]))
        info = ", ".join(g["result"] for g in m["games"]) or (
            "неявка соперника" if m.get("forfeit") else
            "отменена, игрок выбыл" if m.get("cancelled") else "не сыграна")
        body = [name(white, "#ffffff"), name(black, "#222222"), ft.Text(info, size=11, color=PALE)]
    return ft.Container(ft.Column(body, spacing=1, tight=True), width=COL_W - 16,
                        padding=6, border=ft.Border.all(1, "#999999"), border_radius=4)


def _cell(text, w=46, bold=False, bg=None):
    return ft.Container(ft.Text(text, size=12, color=INK, no_wrap=True, text_align=ft.TextAlign.CENTER,
                                weight=ft.FontWeight.BOLD if bold else None),
                        width=w, height=28, alignment=ft.Alignment.CENTER, bgcolor=bg,
                        border=ft.Border.all(1, "#999999"))


def _title(t: dict, n: int) -> ft.Control:
    text = f"{t.get('name') or 'Турнир'} · {t['date']} · участников: {n}"
    if t.get("control"):
        text += f" · {t['control']}"
    return ft.Text(text, size=18, weight=ft.FontWeight.BOLD, color=INK)


def crosstable(t: dict, store) -> ft.Control:
    """Кросс-таблица кругового турнира: результат строки против столбца."""
    order = [r["id"] for r in logic._table(t)]
    pts = {r["id"]: r for r in logic._table(t)}
    val = {"1-0": (1, 0), "0-1": (0, 1), logic.DRAW: (.5, .5)}
    res = {}
    for g in t["games"]:
        a, b = val[g["result"]]
        res.setdefault((g["white"], g["black"]), []).append(a)
        res.setdefault((g["black"], g["white"]), []).append(b)
    fmt = lambda x: "½" if x == .5 else f"{x:g}"
    head = [_cell("", 130)] + [_cell(str(i + 1)) for i in range(len(order))] + \
           [_cell("Очки", 56, True), _cell("Место", 56, True)]
    rows = [ft.Row(head, spacing=0)]
    for n, pid in enumerate(order):
        cells = [_cell(f"{n + 1}. {t['names'][pid]}" + (" (выбыл)" if pts[pid]["out"] else ""), 130)]
        for other in order:
            if other == pid:
                cells.append(_cell("", bg="#dddddd"))
            else:
                v = res.get((pid, other))
                cells.append(_cell(" ".join(fmt(x) for x in v) if v else ""))
        cells += [_cell(f"{pts[pid]['pts']:g}", 56, True), _cell(str(n + 1), 56, True)]
        rows.append(ft.Row(cells, spacing=0))
    return ft.Container(ft.Column([_title(t, len(order)), ft.Column(rows, spacing=0)],
                                  spacing=12, tight=True), bgcolor="#ffffff", padding=16)


def sheet(t: dict, store) -> ft.Control:
    """Страница для печати на белом фоне. Круговой — кросс-таблица; швейцарка и сетка —
    колонки по турам/кругам, в конце итоговые места."""
    if t.get("format") == "rr":
        return crosstable(t, store)
    info = logic.build(t)
    swiss = t.get("format") == "sw"
    depth = max(g["depth"] for g in info["groups"]) + 1
    columns = []
    for d in range(depth):
        cells = [ft.Text(f"{'Тур' if swiss else 'Круг'} {d + 1}", size=14, weight=ft.FontWeight.BOLD, color=INK)]
        for g in (x for x in info["groups"] if x["depth"] == d):
            if not swiss:
                cells.append(ft.Text(logic.group_title(g), size=12, weight=ft.FontWeight.BOLD,
                                     color="#1a5fb4"))
            cells += [b for b in (_match_box(t, m) for m in g["matches"]) if b]
        columns.append(ft.Column(cells, spacing=6, width=COL_W,
                                 horizontal_alignment=ft.CrossAxisAlignment.START))
    rows = logic.standings(t, store.players, store.games_by_id()) if info["done"] else []
    if rows:
        cells = [ft.Text("Итоговые места", size=14, weight=ft.FontWeight.BOLD, color=INK)]
        cells += [ft.Text(f"{r['place']}.  {r['name']}"
                          + (f"  ·  {r['points']:g}" if "points" in r else "")
                          + ("  (выбыл)" if r.get("out") else ""), size=13, color=INK, no_wrap=True,
                          weight=ft.FontWeight.BOLD if r["rank"] <= 3 else None)
                  for r in rows]
        columns.append(ft.Column(cells, spacing=4, width=COL_W))
    return ft.Container(
        ft.Column([_title(t, len(t["names"])),
                   ft.Row(columns, spacing=8, vertical_alignment=ft.CrossAxisAlignment.START)],
                  spacing=12, tight=True),
        bgcolor="#ffffff", padding=16)


def rating_sheet(store) -> ft.Control:
    """Таблица рейтинга клуба для печати: место, игрок, Эло, партии, победы/ничьи/поражения."""
    stats = {pid: store.stats(pid) for pid in store.players}
    head = [_cell("№", 40, True), _cell("Игрок", 150, True), _cell("Эло", 60, True),
            _cell("Партий", 64, True), _cell("В", 40, True), _cell("Н", 40, True),
            _cell("П", 40, True)]
    rows = [ft.Row(head, spacing=0)]
    for n, (pid, p) in enumerate(store.ranking(), start=1):
        s = stats[pid]
        rows.append(ft.Row([_cell(str(n), 40), _cell(p["name"], 150), _cell(f"{p['elo']:.0f}", 60, True),
                            _cell(str(s["games"]), 64), _cell(str(s["wins"]), 40),
                            _cell(str(s["draws"]), 40), _cell(str(s["losses"]), 40)], spacing=0))
    import datetime
    title = f"Рейтинг клуба · {datetime.date.today().strftime('%d.%m.%Y')}"
    return ft.Container(
        ft.Column([ft.Text(title, size=18, weight=ft.FontWeight.BOLD, color=INK),
                   ft.Column(rows, spacing=0)], spacing=12, tight=True),
        bgcolor="#ffffff", padding=16)


# ---------- PNG -> PDF ----------

def _chunks(png: bytes):
    pos = 8
    while pos < len(png):
        size, kind = struct.unpack(">I4s", png[pos:pos + 8])
        yield kind, png[pos + 8:pos + 8 + size]
        pos += 12 + size


def _unfilter(raw: bytes, w: int, h: int, bpp: int) -> bytes:
    """Снимает PNG-фильтры (8 бит, без чересстрочности)."""
    stride = w * bpp
    out = bytearray()
    prev = bytearray(stride)
    pos = 0
    for _ in range(h):
        kind, line = raw[pos], bytearray(raw[pos + 1:pos + 1 + stride])
        pos += 1 + stride
        if kind == 1:
            for c in range(bpp):
                acc = 0
                for i in range(c, stride, bpp):
                    acc = (acc + line[i]) & 255
                    line[i] = acc
        elif kind == 2:
            line = bytearray((a + b) & 255 for a, b in zip(line, prev))
        elif kind == 3:
            for i in range(stride):
                left = line[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + ((left + prev[i]) >> 1)) & 255
        elif kind == 4:
            for i in range(stride):
                a = line[i - bpp] if i >= bpp else 0
                b, c = prev[i], (prev[i - bpp] if i >= bpp else 0)
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pred = a if pa <= pb and pa <= pc else b if pb <= pc else c
                line[i] = (line[i] + pred) & 255
        elif kind != 0:
            raise ValueError("bad png filter")
        out += line
        prev = line
    return bytes(out)


def png_to_pdf(png: bytes, ratio: float = RATIO) -> bytes:
    """Страница PDF с картинкой (без внешних библиотек). Прозрачность отбрасывается:
    лист всегда на белом фоне."""
    if png[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a png")
    data = b""
    for kind, body in _chunks(png):
        if kind == b"IHDR":
            w, h, depth, ctype, _, _, interlace = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            data += body
    if depth != 8 or interlace or ctype not in (2, 6):
        raise ValueError("unsupported png")
    pixels = _unfilter(zlib.decompress(data), w, h, 3 if ctype == 2 else 4)
    if ctype == 6:
        rgb = bytearray(w * h * 3)
        for c in range(3):
            rgb[c::3] = pixels[c::4]
        pixels = bytes(rgb)
    stream = zlib.compress(pixels, 6)
    pw, ph = w / ratio * 0.75, h / ratio * 0.75
    content = f"q {pw:.2f} 0 0 {ph:.2f} 0 0 cm /Im0 Do Q".encode()
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {pw:.2f} {ph:.2f}] "
         f"/Resources << /XObject << /Im0 5 0 R >> >> /Contents 4 0 R >>").encode(),
        b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream",
        (f"<< /Type /XObject /Subtype /Image /Width {w} /Height {h} /ColorSpace /DeviceRGB "
         f"/BitsPerComponent 8 /Filter /FlateDecode /Length {len(stream)} >>\nstream\n"
         ).encode() + stream + b"\nendstream",
    ]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for number, body in enumerate(objs, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += (f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n"
            ).encode()
    return bytes(out)


# ---------- сохранение файла ----------

async def save_file(picker, data: bytes, name: str, ext: str) -> str:
    """Предлагает выбрать место и сохраняет файл. Возвращает текст для экрана."""
    if picker is None:
        return "Сохранение файлов недоступно"
    path = await picker.save_file(file_name=name, allowed_extensions=[ext], src_bytes=data)
    # на ПК выбор файла возвращает путь, но сам файл мог не записаться
    if path and (not os.path.exists(path) or os.path.getsize(path) != len(data)):
        try:
            with open(path, "wb") as f:
                f.write(data)
        except OSError:
            return "Не удалось записать файл"
    return f"Сохранено: {os.path.basename(path)}" if path else ""


# ---------- окно предпросмотра ----------

def show(page: ft.Page, picker, content: ft.Control, title: str = "Сетка турнира",
         name: str = "setka"):
    """Показывает лист на экране; кнопки сохраняют PNG или PDF."""
    shot = ft.Screenshot(content=content)
    status = ft.Text("", size=12)

    async def capture() -> bytes | None:
        try:
            # без задержки сразу после нажатия кнопки снимается только часть листа
            return await shot.capture(pixel_ratio=RATIO, delay=ft.Duration(milliseconds=500))
        except Exception as ex:  # noqa: BLE001 - показываем причину на экране
            status.value = f"Не удалось получить картинку: {ex}"
            page.update()
            return None

    async def save(data: bytes, name: str, ext: str):
        status.value = await save_file(picker, data, name, ext)
        page.update()

    async def png(e):
        status.value = "Готовлю картинку…"
        page.update()
        data = await capture()
        if data:
            status.value = ""
            await save(data, f"{name}.png", "png")

    async def pdf(e):
        status.value = "Готовлю PDF…"
        page.update()
        data = await capture()
        if not data:
            return
        try:
            data = await asyncio.to_thread(png_to_pdf, data)
        except Exception:  # noqa: BLE001
            status.value = "PDF не получился, сохраните PNG"
            page.update()
            return
        status.value = ""
        await save(data, f"{name}.pdf", "pdf")

    page.show_dialog(ft.AlertDialog(
        title=ft.Text(title),
        content=ft.Column([
            ft.Container(ft.Column([ft.Row([shot], scroll=ft.ScrollMode.ALWAYS)],
                                   scroll=ft.ScrollMode.ALWAYS), height=360, width=360,
                         border=ft.Border.all(1, "#cccccc")),
            status], tight=True),
        actions=[ft.TextButton("PNG", icon=ft.Icons.IMAGE, on_click=png),
                 ft.TextButton("PDF", icon=ft.Icons.PICTURE_AS_PDF, on_click=pdf),
                 ft.TextButton("Закрыть", on_click=lambda e: page.pop_dialog())]))
