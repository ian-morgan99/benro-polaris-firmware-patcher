"""Run in a dedicated Meson build of c87396031 with research capture enabled.

Build tests/test-pentax-config-name-path and camlibs/ptp2/ptp2.so first.
Uses a copy of the test and its mock PTP transport. Never opens USB.
Optionally set OBSERVED to an extracted 576-byte 0x900f response body.
Otherwise use only the status fields from the v143 trace.
"""
import os
from pathlib import Path
import shlex
import subprocess

if 'OBSERVED' in os.environ:
    if Path(os.environ['OBSERVED']).stat().st_size != 576:
        raise ValueError("Expected 576 bytes of Pentax conditions without PTP header")

target = 'tests/test-pentax-config-name-path'
commands = subprocess.check_output(['ninja', '-t', 'commands', target], text=True)
compile_cmd, link_cmd = [shlex.split(line) for line in commands.splitlines() if target in line]
source = Path(compile_cmd[-1])
assert source.name == 'test-pentax-config-name-path.c'
code = source.read_text()
anchor = '                CHECK (set_single (cam, "pentaxbulbtimerprobe", probe, context) < GP_OK);'
assert code.count(anchor) == 2
code = code.replace("static int wire_requests;", "static int wire_requests, replay;")
read = "        return handler->putfunc (params, handler->priv, sizeof (conditions), conditions);"
assert code.count(read)==1
code = code.replace(read, """
        if (replay) {
                unsigned char raw[576] = {
                        [104] = 0x0c, [184] = 9, [272] = 20, [276] = 1, [504] = 0xc5
                };
                if (getenv ("OBSERVED")) {
                        FILE *input = fopen (getenv ("OBSERVED"), "rb");
                        if (!input || fread (raw, 1, sizeof (raw), input) != sizeof (raw))
                                abort ();
                        fclose (input);
                }
                return handler->putfunc (params, handler->priv, sizeof (raw), raw);
        }
""" + read)
extra = """
                replay=1;
                /* Model the two flags set by library.c after pre-vendor 0x2017. */
                params->pentax.recovery_required = 1;
                params->pentax.recovery_conditions_unreadable = 1;
                {
                        CameraWidget *conditions=NULL;
                        const char *status=NULL;
                        CHECK (get_single(cam, "pentaxconditions", &conditions, context) == GP_OK);
                        CHECK (gp_widget_get_value(conditions, &status) == GP_OK);
                        CHECK (strstr(status,"bulb-timer=yes;") && strstr(status,"bulb-seconds=20/1;"));
                        CHECK (strstr (status, "shooting=no; processing=no; task-changing=no;"));
                        CHECK (strstr (status, "Tv-changeable=no;"));
                        gp_widget_free (conditions);
                        int initial = wire_requests;
                        int result = set_single (cam, "pentaxbulbtimerprobe", probe, context);
                        printf ("recovery set: rc=%d requests=%d Green=%d\\n",
                                result, wire_requests - initial, green_count);
                        CHECK (result == GP_ERROR_CAMERA_BUSY);
                        CHECK (initial == wire_requests && !green_count && timer_enabled);
                }
                replay=0;
                /* Restore the original fixture's clean session for comparison. */
                params->pentax.recovery_required = 0;
                params->pentax.recovery_conditions_unreadable = 0;
                CHECK (gp_widget_set_changed (probe, 1) == GP_OK);
"""
copy = Path('tests/green-observed.c')
copy.write_text(code.replace(anchor, extra + anchor, 1))
obj = compile_cmd[compile_cmd.index('-o') + 1]
compile_cmd[-1] = str(copy)
for cmd in (compile_cmd, link_cmd):
    args = [arg.replace(obj, 'tests/green-observed.o') for arg in cmd]
    subprocess.run(['tests/green-observed' if arg == target else arg for arg in args], check=True)
subprocess.run(['tests/green-observed'], check=True,
               env=dict(os.environ, CAMLIBS=str(Path('camlibs/ptp2').resolve())))
