"""Global hotkeys via the global-hotkeys package (WinAPI-backed)."""

from collections.abc import Callable


class HotkeyManager:
    """Registers system-wide hotkey bindings.

    Each binding has an `on_press` (combo goes down) and optional `on_release`
    (combo comes up) callback — press-and-hold combos use both, toggle-style
    combos just `on_press`.
    """

    def __init__(self) -> None:
        self._bindings: list[dict] = []
        self._registered = False

    def add(self, hotkey: str, on_press: Callable[[], None],
            on_release: Callable[[], None] | None = None) -> None:
        self._bindings.append({
            "hotkey": hotkey,
            "on_press_callback": on_press,
            "on_release_callback": on_release,
            "actuate_on_partial_release": True,
        })

    def start(self) -> None:
        import global_hotkeys

        global_hotkeys.register_hotkeys(self._bindings)
        global_hotkeys.start_checking_hotkeys()
        self._registered = True

    def stop(self) -> None:
        if self._registered:
            import global_hotkeys

            global_hotkeys.stop_checking_hotkeys()
            global_hotkeys.clear_hotkeys()
            self._registered = False


class PushToTalk(HotkeyManager):
    """A single press-and-hold binding (kept for the simple dictation case)."""

    def __init__(self, hotkey: str, on_press: Callable[[], None],
                 on_release: Callable[[], None]):
        super().__init__()
        self.hotkey = hotkey
        self.add(hotkey, on_press, on_release)
