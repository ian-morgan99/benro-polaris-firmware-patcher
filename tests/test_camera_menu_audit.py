from pathlib import Path
from runpy import run_path

audit = run_path(str(Path(__file__).parents[1] / "scripts/audit-camera-menus.py"))["audit"]
MENU = "SP_SendMsgToApp success;type[1],code[268],val[RD:0;V:1;R:1/125,1/800,;]"
BULB = "SP_SendMsgToApp success;type[1],code[268],val[RD:1;V:0;R:00-20,;]"
WRITE = "rcv msg from App[7]:type:1;code:261;val:s:1;"


def test_mode_switch_stale_index_and_locked_zero():
    result = audit([MENU, WRITE, BULB, WRITE, WRITE.replace("s:1", "s:0")])
    assert result["counts"] == dict(menus=2, writes=3, conflicts=2, in_range=1)
    assert result["events"][0] == (3, 268, "changed choices", 2, 1)


def test_corrupt_or_missing_menu_cannot_validate_write():
    for bad in ["V:-1;R:a,", "V:2;R:a,b,", "V:0;R:", "V:0;R:a,,b,"]:
        result = audit([MENU, MENU.split("V:")[0] + bad + ";]", WRITE])
        assert result["counts"]["invalid"] == result["counts"]["unknown"] == 1
    assert audit([MENU, "usb_disconnect", WRITE])["counts"]["unknown"] == 1
    assert audit([MENU, MENU[:-3], WRITE])["counts"]["unparsed"] == 1


def test_aperture_field_and_duplicate_choices():
    menu = MENU.replace("268", "275").replace("1/125,1/800", "f/2,f/2")
    result = audit([menu, WRITE.replace("261", "276").replace("s:1", "fNum:1")])
    assert result["counts"]["duplicates"] == result["counts"]["in_range"] == 1


def test_read_probes_do_not_count_as_writes():
    probe = "rcv msg from App[13]:type:2;code:258;val:-100"
    assert audit([probe, probe.replace("258", "261")])["counts"] == {"probes": 2}
