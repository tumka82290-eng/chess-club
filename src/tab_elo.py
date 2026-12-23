"""Вкладка 1: пересчёт Эло обоих соперников."""
import flet as ft

K_VALUES = ["40", "20", "10"]


def expected(ra: float, rb: float) -> float:
    return 1 / (1 + 10 ** ((rb - ra) / 400))


def new_ratings(ra, rb, score_a, ka, kb):
    ea = expected(ra, rb)
    return ra + ka * (score_a - ea), rb + kb * ((1 - score_a) - (1 - ea))


def build(page: ft.Page) -> ft.Control:
    def player(title):
        rating = ft.TextField(label="Рейтинг", value="1500", width=150,
                              keyboard_type=ft.KeyboardType.NUMBER)
        k = ft.Dropdown(label="K", value="20", width=150,
                        options=[ft.DropdownOption(key=v, text=v) for v in K_VALUES])
        card = ft.Card(content=ft.Container(padding=16, content=ft.Column(
            [ft.Text(title, size=18, weight=ft.FontWeight.BOLD), rating, k], tight=True)))
        return rating, k, card

    ra_f, ka_f, card_a = player("Игрок 1")
    rb_f, kb_f, card_b = player("Игрок 2")
    result = ft.RadioGroup(value="1", content=ft.Row([
        ft.Radio(value="1", label="Победил 1"),
        ft.Radio(value="0.5", label="Ничья"),
        ft.Radio(value="0", label="Победил 2"),
    ], wrap=True, tight=True))
    out = ft.Column(horizontal_alignment=ft.CrossAxisAlignment.CENTER)

    def calc(e=None):
        try:
            ra = float(ra_f.value.replace(",", "."))
            rb = float(rb_f.value.replace(",", "."))
            if not (0 <= ra <= 4000 and 0 <= rb <= 4000):
                raise ValueError
        except ValueError:
            out.controls = [ft.Text("Рейтинг — число от 0 до 4000", color=ft.Colors.RED)]
            return
        ka, kb = int(ka_f.value), int(kb_f.value)
        ea = expected(ra, rb)
        na, nb = new_ratings(ra, rb, float(result.value), ka, kb)

        rows = []
        for name, score in (("Победа 1", 1), ("Ничья", 0.5), ("Победа 2", 0)):
            a, b = new_ratings(ra, rb, score, ka, kb)
            rows.append(ft.DataRow(cells=[
                ft.DataCell(ft.Text(name)),
                ft.DataCell(ft.Text(f"{a - ra:+.1f}")),
                ft.DataCell(ft.Text(f"{b - rb:+.1f}")),
            ]))
        out.controls = [
            ft.Text(f"Ожидаемый результат: {ea:.0%} / {1 - ea:.0%}"),
            ft.Text(f"Игрок 1: {na:.0f} ({na - ra:+.1f})", size=22),
            ft.Text(f"Игрок 2: {nb:.0f} ({nb - rb:+.1f})", size=22),
            ft.DataTable(columns=[ft.DataColumn(label=ft.Text(t))
                                  for t in ("Исход", "Игрок 1", "Игрок 2")], rows=rows),
        ]

    for field in (ra_f, rb_f):
        field.on_change = calc
    for dd in (ka_f, kb_f):
        dd.on_select = calc
    result.on_change = calc
    calc()

    return ft.Column(
        [ft.Row([card_a, card_b], wrap=True, alignment=ft.MainAxisAlignment.CENTER),
         result, out],
        scroll=ft.ScrollMode.AUTO, expand=True,
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
    )
