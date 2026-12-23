import flet as ft

import tab_elo
from store import Store
from tab_games import GamesTab
from tab_match import MatchTab
from tab_players import PlayersTab
from tab_settings import SettingsTab, apply_theme
from tab_tournament import TournamentTab


def main(page: ft.Page):
    page.title = "Шахматный клуб"
    page.padding = 8
    store = Store()
    picker = ft.FilePicker()  # выбор файла PGN и сохранение картинки/PDF
    page.services.append(picker)
    apply_theme(page, store)

    def changed():
        """Игроки или рейтинги изменились: перерисовать зависящие вкладки."""
        players.refresh()
        match.refresh()
        games.refresh()
        tournament.refresh()
        # после кнопок в диалогах Flet сам не перерисовывает экран под ними
        page.update()

    players = PlayersTab(page, store, changed)
    match = MatchTab(page, store)
    games = GamesTab(page, store, changed, picker)
    tournament = TournamentTab(page, store, changed, picker)
    settings = SettingsTab(page, store, changed, picker)

    items = [
        ("Эло", ft.Icons.CALCULATE, tab_elo.build(page)),
        ("Игроки", ft.Icons.PEOPLE, players.control),
        ("Подбор", ft.Icons.PERSON_SEARCH, match.control),
        ("Партии", ft.Icons.HISTORY, games.control),
        ("Турнир", ft.Icons.EMOJI_EVENTS, tournament.control),
        ("Ещё", ft.Icons.MORE_HORIZ, settings.control),
    ]
    banner = ft.Container(visible=False, padding=10, border_radius=8, bgcolor="#fff3cd")

    def show_banner(note: str = ""):
        old = store.old_file()
        banner.visible = bool(old or note)
        if not banner.visible:
            return
        if not old:
            banner.content = ft.Text(note, color="#222222")
            return

        def move(e):
            try:
                text = store.import_old(old)
            except (ValueError, OSError) as ex:
                text = str(ex)
            changed()
            show_banner(text)
            page.update()

        def ask_delete(e):
            def yes(e):
                page.pop_dialog()
                old.unlink(missing_ok=True)
                show_banner()
                page.update()

            page.show_dialog(ft.AlertDialog(
                title=ft.Text("Удалить старые данные?"),
                content=ft.Text(f"Файл {old} будет удалён без возможности вернуть."),
                actions=[ft.TextButton("Отмена", on_click=lambda e: page.pop_dialog()),
                         ft.TextButton("Удалить", on_click=yes)]))

        banner.content = ft.Column([
            ft.Text(f"Найдены старые данные: {old}", color="#222222", size=13),
            ft.Row([ft.FilledButton("Перенести", on_click=move),
                    ft.OutlinedButton("Удалить", on_click=ask_delete)], wrap=True)],
            tight=True)

    show_banner()
    page.add(banner)
    page.add(ft.SafeArea(expand=True, content=ft.Tabs(
        length=len(items), expand=True,
        content=ft.Column(expand=True, controls=[
            ft.TabBar(scrollable=False, label_padding=0,
                      tabs=[ft.Tab(label=name, icon=icon) for name, icon, _ in items]),
            ft.TabBarView(expand=True, controls=[
                ft.Container(view, padding=8) for _, _, view in items]),
        ]),
    )))


if __name__ == "__main__":
    ft.run(main)
