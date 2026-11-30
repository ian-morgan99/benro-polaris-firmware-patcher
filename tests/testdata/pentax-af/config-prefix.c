/* Minimal, faithful excerpt of camlibs/ptp2/config.c used ONLY as a pytest
 * fixture for tests/test_pentax_af_regression.py.
 *
 * Extracted verbatim from our libgphoto2 fork by:
 *   git -C <fork> show 089ae66c74f02f8b0305ffd5847ef18f56d880c4^:camlibs/ptp2/config.c
 * commit f48a05e08b54d6d433a556c2df512987a51ce742
 *
 * It is not compilable and is not meant to be. Its purpose is to give the AF
 * regression suite a real, pinned input for scripts/check-af-fix.py so the
 * checker itself cannot silently stop checking anything -- the exact failure
 * mode recorded in the header of that script (it once "passed" while looking
 * for _set_Pentax_AutofocusDrive, which does not exist).
 */
_get_Pentax_AutofocusDrive (CONFIG_GET_ARGS)
{
	PTPParams *params = &camera->pl->params;
	int val = 0;

	if (!params->pentax.supported_model || !params->pentax.vendor_mode_enabled ||
	    !pentax_model_supports_pc_live_view (params->pentax.model_no))
		return GP_ERROR_NOT_SUPPORTED;
	gp_widget_new (GP_WIDGET_TOGGLE, _(menu->label), widget);
	gp_widget_set_name (*widget, menu->name);
	gp_widget_set_value (*widget, &val);
	return GP_OK;
}

_put_Pentax_AutofocusDrive (CONFIG_PUT_ARGS)
{
	PTPParams *params = &camera->pl->params;
	PTPPropValue live_view;
	PentaxConditions conditions;
	unsigned char *data = NULL;
	unsigned int size = 0, attempt;
	uint32_t release_mode;
	uint16_t ptpres;
	int val, result;

	CR (gp_widget_get_value (widget, &val));
	if (!val)
		return GP_OK;
	if (!params->pentax.supported_model || !params->pentax.vendor_mode_enabled ||
	    !pentax_model_supports_pc_live_view (params->pentax.model_no))
		return GP_ERROR_NOT_SUPPORTED;
	result = _pentax_readiness_preflight (params, &conditions);
	if (result < GP_OK)
		return result;
	CR (pentax_it2_release_mode (params->pentax.vendor_ext_version,
		&conditions, &release_mode));
	memset (&live_view, 0, sizeof (live_view));
	ptpres = ptp_getdevicepropvalue (params,
		PTP_DPC_PENTAX_UsbLiveViewMode, &live_view, PTP_DTC_UINT8);
	if (ptpres != PTP_RC_OK)
		return translate_ptp_result (ptpres);
	if (live_view.u8 != 1) {
		gp_context_error (ptp_context_get (params->data),
			_("Pentax autofocus drive requires active PC live view."));
		return GP_ERROR_NOT_SUPPORTED;
	}
	GP_LOG_D ("Pentax autofocus drive: release_mode=%u, focus_mode=1, "
		"mwb_mode=0, sync_mode=0, aperture_reset=0", release_mode);
	ptpres = ptp_pentax_initiate_capture (params, release_mode, 1, 0, 0, 0);
	if (ptpres != PTP_RC_OK)
		return translate_ptp_result (ptpres);
	/* Bounded proof that AF settles without creating a still-transfer
	 * candidate. Never delete a candidate here: that would risk user data. */
	for (attempt = 1; attempt <= 20; attempt++) {
		if (gp_context_cancel (ptp_context_get (params->data)) ==
		    GP_CONTEXT_FEEDBACK_CANCEL)
			return GP_ERROR_CANCEL;
		usleep (100000);
		free (data); data = NULL; size = 0;
		ptpres = ptp_pentax_get_all_conditions (params, &data, &size);
		if (ptpres != PTP_RC_OK)
			continue;
		result = pentax_parse_conditions (data, size, &conditions);
		if (result < GP_OK)
			continue;
		if (pentax_get_u32le (data + 36) != 0) {
			free (data);
			gp_context_error (ptp_context_get (params->data),
				_("Pentax autofocus unexpectedly created a transfer candidate; refusing to discard it."));
			return GP_ERROR_CAMERA_BUSY;
		}
		if (!(conditions.activity_flags &
		    (PENTAX_CONDITION_ACTIVITY_SHOOTING |
		     PENTAX_CONDITION_ACTIVITY_PROCESSING))) {
			free (data);
			if (alreadyset) *alreadyset = 1;
			return GP_OK;
		}
	}
	free (data);
	return GP_ERROR_TIMEOUT;
}

/* ptp2_settings[] row (verbatim, single line) */
	{ N_("Drive Pentax Autofocus"), "autofocusdrive", 0, PTP_VENDOR_PENTAX, PTP_OC_PENTAX_InitiateCapture, _get_Pentax_AutofocusDrive, _put_Pentax_AutofocusDrive },
