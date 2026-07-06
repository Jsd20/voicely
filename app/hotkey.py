"""Global push-to-talk hotkey via the global-hotkeys package (WinAPI-backed)."""

from collections.abc import Callable


class PushToTalk:
    """Registers a system-wide press-and-hold hotkey.

    `on_press` fires when the combo goes down (start recording);
    `on_release` fires when it comes up (stop recording and process).
    """

    def __init__(self, hotkey: str, on_press: Callable[[], None], on_release: Callable[[], None]):
        self.hotkey = hotkey
        self.on_press = on_press
        self.on_release = on_release
        self._registered = False

    def start(self) -> None:
        import global_hotkeys

        bindings = [
            {
                "hotkey": self.hotkey,
                "on_press_callback": self.on_press,
                "on_release_callback": self.on_release,
                "actuate_on_partial_release": True,
            }
        ]
        global_hotkeys.register_hotkeys(bindings)
        global_hotkeys.start_checking_hotkeys()
        self._registered = True

    def stop(self) -> None:
        if self._registered:
            import global_hotkeys

            global_hotkeys.stop_checking_hotkeys()
            global_hotkeys.clear_hotkeys()
            self._registered = False
