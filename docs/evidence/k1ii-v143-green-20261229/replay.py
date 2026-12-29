"""Run in a dedicated Meson build of c87396031 with research capture enabled.

Build tests/test-pentax-config-name-path and camlibs/ptp2/ptp2.so first.
Uses a copy of the test and its mock PTP transport. Never opens USB.
"""
import os
from pathlib import Path
import shlex
import subprocess

target = 'tests/test-pentax-config-name-path'
commands = subprocess.check_output(['ninja', '-t', 'commands', target], text=True)
compile_cmd, link_cmd = [shlex.split(line) for line in commands.splitlines() if target in line]
source = Path(compile_cmd[-1])
assert source.name == 'test-pentax-config-name-path.c'
code = source.read_text()
anchor = '                CHECK (set_single (cam, "pentaxbulbtimerprobe", probe, context) < GP_OK);'
assert code.count(anchor) == 2
extra = """
                /* Model the two flags set by library.c after pre-vendor 0x2017. */
                params->pentax.recovery_required = 1;
                params->pentax.recovery_conditions_unreadable = 1;
                {
                        int initial = wire_requests;
                        int result = set_single (cam, "pentaxbulbtimerprobe", probe, context);
                        printf ("recovery set: rc=%d requests=%d Green=%d\\n",
                                result, wire_requests - initial, green_count);
                        CHECK (result == GP_ERROR_CAMERA_BUSY);
                        CHECK (initial == wire_requests && !green_count && timer_enabled);
                }
                /* Restore the original fixture's clean session for comparison. */
                params->pentax.recovery_required = 0;
                params->pentax.recovery_conditions_unreadable = 0;
                CHECK (gp_widget_set_changed (probe, 1) == GP_OK);
"""
copy = Path('tests/green-replay.c')
copy.write_text(code.replace(anchor, extra + anchor, 1))
obj = compile_cmd[compile_cmd.index('-o') + 1]
compile_cmd[-1] = str(copy)
for cmd in (compile_cmd, link_cmd):
    args = [arg.replace(obj, 'tests/green-replay.o') for arg in cmd]
    subprocess.run(['tests/green-replay' if arg == target else arg for arg in args], check=True)
subprocess.run(['tests/green-replay'], check=True,
               env=dict(os.environ, CAMLIBS=str(Path('camlibs/ptp2').resolve())))
