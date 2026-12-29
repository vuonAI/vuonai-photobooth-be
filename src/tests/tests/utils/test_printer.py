import sys
from unittest.mock import MagicMock

import pytest

from photobooth.utils import printer


def test_list_printers_of_this_system():
    assert all(isinstance(name, str) and name for name in printer.list_printers())


def test_list_printers_windows(monkeypatch: pytest.MonkeyPatch):
    win32print = MagicMock(PRINTER_ENUM_LOCAL=2, PRINTER_ENUM_CONNECTIONS=4)
    win32print.EnumPrinters.return_value = [{"pPrinterName": "PDF"}, {"pPrinterName": "Canon G1010 series"}]
    monkeypatch.setitem(sys.modules, "win32print", win32print)
    monkeypatch.setattr(printer.sys, "platform", "win32")

    assert printer.list_printers() == ["Canon G1010 series", "PDF"]


def test_list_printers_linux(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(printer.sys, "platform", "linux")
    monkeypatch.setattr(printer.subprocess, "check_output", lambda *args, **kwargs: "PDF\nCanon_SELPHY_CP1300\n")

    assert printer.list_printers() == ["Canon_SELPHY_CP1300", "PDF"]


@pytest.mark.parametrize("error", [FileNotFoundError("lpstat"), RuntimeError("spooler is down")])
def test_list_printers_without_printing_support(error: Exception, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(printer.sys, "platform", "linux")
    monkeypatch.setattr(printer.subprocess, "check_output", MagicMock(side_effect=error))

    assert printer.list_printers() == []
