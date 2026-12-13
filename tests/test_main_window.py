import main_window


def test_open_output_file_uses_windows_default_app(monkeypatch):
    opened: list[str] = []
    monkeypatch.setattr(main_window.sys, "platform", "win32")
    monkeypatch.setattr(
        main_window.os,
        "startfile",
        lambda path: opened.append(path),
        raising=False,
    )

    main_window.open_output_file("D:/output.mp4")

    assert opened == ["D:/output.mp4"]
