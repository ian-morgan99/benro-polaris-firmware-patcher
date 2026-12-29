"""Run from a dedicated driver Meson build after building all targets.
Extract the pinned startup function and inject PTP results into the mock
config fixture. No camera, firmware or USB transport involved.
"""
from pathlib import Path
import subprocess,os,shlex
target='tests/test-pentax-config-name-path'
cmds=subprocess.check_output(['ninja','-t','commands',target], text=True)
cc,link=[shlex.split(c) for c in cmds.splitlines() if target in c]
source=Path(cc[-1])
original=source.read_text()
s=(source.parent.parent/'camlibs/ptp2/library.c').read_text()
i=s.index('pentax_reconcile_reused_session (PTPParams')
s=s[i:s.index('\n}',i)+2]
header=r"""
#undef GP_LOG_D
#undef GP_LOG_E
#define GP_LOG_D(...) ((void)0)
#define GP_LOG_E(...) ((void)0)
#define gp_context_status(...) ((void)0)
#define ptp_getdevicepropvalue(...) (abort(),0)
static uint16_t status_rc;
#define ptp_pentax_get_all_conditions(p,d,n) status_rc
static int
"""
original=original.replace('static int wire_requests;',header+s+'\nstatic int wire_requests;')
anchor='                params->pentax.green_pre_enable_unknown = 1;\n                apply_green = 1;'
assert anchor in original
original=original.replace(anchor,"""
                params->pentax.vendor_mode_enabled = 0;
                status_rc = PTP_RC_UnknownVendorCode;
                CHECK (!pentax_reconcile_reused_session (params, context));
                CHECK (!params->pentax.green_pre_enable_unknown); /* prior recovery */
                params->pentax.recovery_required = 0;
                status_rc = PTP_RC_GeneralError;
                CHECK (!pentax_reconcile_reused_session (params, context));
                CHECK (!params->pentax.green_pre_enable_unknown);
                params->pentax.recovery_required = 0;
                status_rc = PTP_RC_UnknownVendorCode;
                CHECK (!pentax_reconcile_reused_session (params, context));
                CHECK (params->pentax.green_pre_enable_unknown && params->pentax.recovery_required);
                params->pentax.vendor_mode_enabled = 1;
                apply_green = 1;""")
copy=Path('tests/green-init.c')
copy.write_text(original)
obj=cc[cc.index('-o')+1]
cc[-1]=str(copy)
link[4:4]=['tests/test-pentax-reconcile.p/.._camlibs_ptp2_pentax-utils.c.o','tests/test-pentax-reconcile.p/ptp-storage-stubs.c.o','-lm']
for cmd in (cc,link):
 subprocess.run(['tests/green-init' if a==target else a.replace(obj,'tests/green-init.o') for a in cmd],check=True)
subprocess.run(['tests/green-init'],check=True,env=dict(os.environ,CAMLIBS=str(Path('camlibs/ptp2').resolve())))
