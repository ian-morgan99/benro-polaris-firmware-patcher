from pathlib import Path
import runpy

import pytest

timeline = runpy.run_path(str(Path(__file__).resolve().parents[1] /
                              'scripts/bulb-timeline.py'))['timeline']
START = '[12:34:16:918 INFO] rcv msg from App[6]:type:2;code:264;val:state:1;bulb:5;'
SENT = '[12:34:16:919 INFO] SP_sendMsg success; code[264],val[state:1;path:/app/sd/SP_0001.jpg;]'
STOP = START.replace('16:918', '41:577').replace('state:1', 'state:0')
FILE = '[12:34:48:000 INFO] SP_SendMsgToApp success;code[773],val[path:/app/sd/SP_0001.jpg;]'


def test_late_stop_and_no_delivery():
    log = [START, SENT, STOP, STOP.replace('41:577', '42:577'),
           FILE.replace('0001', '0002'), START.replace('16:918', '49:000'),
           FILE.replace('48:000', '50:000')]
    camera = ['[12:34:22:019 INFO] ----bulb time end',
              'boundary=initiate-return ptp=0x2001',
              '[12:34:43:214 INFO] recv_ipc_msg success; code[264],val[state:0;]',
              'PTP No Device', '12:34:50 [camera-usb] camera-state: usb_present=0']
    result = timeline(log, camera, 1)
    assert not result['matching_publications']
    assert result['events'][2:] == [
        ('M', 3, 24659, 'stop-request'), ('M', 4, 25659, 'stop-request'),
        ('C', 1, 5101, 'bulb-end'), ('C', 2, None, 'initiate-accepted'),
        ('C', 3, 26296, 'ipc-stop'), ('C', 4, None, 'ptp-no-device')]


def test_path_and_duplicate_notifications():
    assert timeline([START, SENT, FILE, FILE, FILE.replace('jpg', 'dng')], [], 1)[
        'matching_publications'] == ['sp_0001.dng', 'sp_0001.jpg']
    with pytest.raises(ValueError):
        timeline([STOP], [], 1)


def test_usb_loss_ends_camera_window():
    log = ['12:35:10 [camera-usb] camera-state: usb_present=0',
           '[12:35:20:010 INFO] getCameraConfig from local']
    assert timeline([START], log, 1)['events'][1:] == [('C', 1, None, 'usb-absent')]
