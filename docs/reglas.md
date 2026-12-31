# Reglas de negocio → pruebas

Ésta es la compuerta real de calidad (más que el % de cobertura): cada regla del dominio tiene al menos una
prueba que falla si la regla se rompe. Las referencias usan `ruta::prueba` relativa a la raíz del repo
(`backend/tests/`, `backend/tests/pg/` para PostgreSQL real y `e2e/` para los escenarios por rol);
`backend/tests/test_reglas_doc.py` verifica que cada prueba citada exista (y corre en el CI).

Para agregar una regla: escribe la prueba primero, agrégala a la tabla y corre `pytest`. Una prueba entra sólo
con una razón nombrable (regla con fecha, defecto reproducido, variante real de los datos o invariante), llama
al código y nunca copia su fórmula; las cifras de control están en la sección 10.

## 1. VIN (ISO 3779 / 49 CFR 565) · `app/analyzers/vin_decoder.py`

| # | Regla | Pruebas |
|---|---|---|
| V1 | El VIN se normaliza (mayúsculas, sin guiones ni espacios) antes de validar | `backend/tests/test_vin_decoder.py::test_normalize_vin`, `backend/tests/test_vin_decoder.py::test_normalized_vin_checksum_matches_reference` |
| V2 | Exactamente 17 caracteres | `backend/tests/test_vin_decoder.py::test_decode_too_short_invalid_format`, `backend/tests/test_vin_decoder.py::test_decode_too_long_invalid_format` |
| V3 | I, O y Q prohibidas en cualquier posición | `backend/tests/test_vin_decoder.py::test_decode_contains_letter_I_invalid`, `backend/tests/test_vin_decoder.py::test_decode_contains_letter_O_invalid`, `backend/tests/test_vin_decoder.py::test_decode_contains_letter_Q_invalid` |
| V4 | Dígito verificador (posición 9): transliteración + pesos, módulo 11 | `backend/tests/test_vin_decoder.py::test_decode_valid_checksum_known_vin`, `backend/tests/test_vin_decoder.py::test_decode_invalid_checksum_emits_warning`, `backend/tests/test_vin_decoder.py::test_exactly_one_check_digit_is_valid`, `backend/tests/test_formatos_reales.py::test_vin_publicado_tiene_el_digito_verificador_de_su_fuente` |
| V5 | Resto 10 se escribe «X» (un «0» en su lugar es inválido) | `backend/tests/test_vin_decoder.py::test_check_digit_x_means_remainder_10` |
| V6 | Año modelo (posición 10) con ciclo decidido por la posición 7 (número → 1980-2009, letra → 2010-2039) | `backend/tests/test_vin_decoder.py::test_decode_year_extraction`, `backend/tests/test_vin_decoder.py::test_year_cycle_disambiguated_by_position_7` |
| V7 | U, Z y 0 no son códigos de año: año sin decodificar, formato válido | `backend/tests/test_vin_decoder.py::test_year_codes_not_in_standard_yield_none` |
| V8 | Fabricante por WMI con marcas hermanas (Honda↔Acura, Toyota↔Lexus); WMI desconocido no es alarma | `backend/tests/test_vin_decoder.py::test_decode_honda_wmi_2hg`, `backend/tests/test_vin_decoder.py::test_honda_5j8_decodes_acura`, `backend/tests/test_vin_decoder.py::test_lexus_jth_alias`, `backend/tests/test_vin_decoder.py::test_decode_unknown_wmi_no_alarm` |
| V9 | Respaldo por prefijo de 2 caracteres sólo si hay ≥3 WMI con ese prefijo | `backend/tests/test_vin_decoder.py::test_wmi_two_char_fallback_needs_three_entries` |
| V10 | Un VIN europeo válido que no lleva el dígito norteamericano tiene formato válido y checksum inválido (no es alarma por sí solo) | `backend/tests/test_formatos_reales.py::test_vin_europeo_valido_no_pasa_el_digito_norteamericano_y_no_es_formato_invalido` |

## 2. VIN físico contra el anuncio · `app/analyzers/vin_check.py`

| # | Regla | Pruebas |
|---|---|---|
| C1 | Marca del VIN distinta a la del anuncio = alerta alta (posible placa clonada); marcas hermanas sí coinciden | `backend/tests/test_vin_check.py::test_make_mismatch_high_alert`, `backend/tests/test_vin_check.py::test_make_alias_match_no_alert` |
| C2 | Año: ±1 baja (modelo vs fabricación), 2-3 media, >3 alta | `backend/tests/test_vin_check.py::test_year_within_tolerance_low_alert_only`, `backend/tests/test_vin_check.py::test_year_off_by_2_medium_alert`, `backend/tests/test_vin_check.py::test_year_off_by_5_high_alert` |
| C3 | VIN en la descripción distinto al físico = alta y sin coincidencia | `backend/tests/test_vin_check.py::test_vin_in_description_extracted_and_compared`, `backend/tests/test_vin_check.py::test_any_high_alert_breaks_match_even_if_make_and_year_match`, `backend/tests/test_vin_check.py::test_vin_in_description_match_no_alert` |
| C4 | VIN consultado en REPUVE distinto al físico = alta (clonación) | `backend/tests/test_vin_check.py::test_repuve_vin_mismatch_high_alert`, `backend/tests/test_vin_check.py::test_repuve_vin_match_no_alert`, `backend/tests/test_vin_check.py::test_repuve_without_vin_no_alert` |
| C5 | Formato inválido = alta y sin coincidencia | `backend/tests/test_vin_check.py::test_short_vin_returns_high_alert_no_match`, `backend/tests/test_vin_check.py::test_vin_with_prohibited_char_high_alert` |
| C6 | Checksum inválido = alerta media informativa que no decide la coincidencia | `backend/tests/test_vin_check.py::test_invalid_checksum_is_medium_and_does_not_decide_match` |
| C7 | El VIN escaneado se normaliza antes de comparar | `backend/tests/test_vin_check.py::test_scanned_vin_is_normalized_before_comparing`, `backend/tests/test_vin_check.py::test_valid_vin_matching_listing_has_no_alerts` |
| C8 | NHTSA (oficial) confirma marca y carrocería; si no responde, se sigue con el decoder local | `backend/tests/test_nhtsa.py::test_check_with_enrichment_make_mismatch_via_nhtsa`, `backend/tests/test_nhtsa.py::test_check_with_enrichment_body_class_mismatch_alerts`, `backend/tests/test_nhtsa.py::test_check_with_enrichment_no_nhtsa_falls_back`, `backend/tests/test_nhtsa.py::test_decode_vin_returns_none_on_timeout` |

## 3. Consultas a registros oficiales

| # | Regla | Pruebas |
|---|---|---|
| R1 | REPUVE: «robado», «sin reportes», «no encontrado» y situación legal irregular se interpretan del HTML oficial | `backend/tests/test_repuve_parser.py::test_parse_response_robado`, `backend/tests/test_repuve_parser.py::test_parse_response_sin_reportes`, `backend/tests/test_repuve_parser.py::test_parse_response_no_encontrado`, `backend/tests/test_repuve_parser.py::test_parse_response_situacion_legal_irregular` |
| R2 | Placa y NIV se validan antes de consultar | `backend/tests/test_repuve_parser.py::test_is_valid_plate`, `backend/tests/test_repuve_parser.py::test_is_valid_vin`, `backend/tests/test_repuve_remote_dispatch.py::test_query_invalid_input_short_circuits_before_dispatch`, `backend/tests/test_formatos_reales.py::test_repuve_no_consulta_un_niv_con_i_o_q`, `backend/tests/test_formatos_reales.py::test_repuve_corta_antes_de_consultar_con_un_niv_imposible` |
| R3 | Con `REPUVE_SCRAPER_URL` la consulta va al sidecar con token Bearer; sus fallas degradan sin excepción | `backend/tests/test_repuve_remote_dispatch.py::test_query_dispatches_to_remote_when_scraper_url_set`, `backend/tests/test_repuve_remote_dispatch.py::test_query_remote_includes_bearer_when_token_set`, `backend/tests/test_repuve_remote_dispatch.py::test_query_remote_handles_timeout_gracefully` |
| R4 | El sidecar exige token y placa o VIN | `backend/tests/test_scraper_main.py::test_scrape_with_wrong_token_returns_401`, `backend/tests/test_scraper_main.py::test_scrape_without_token_env_returns_503`, `backend/tests/test_scraper_main.py::test_scrape_without_plate_or_vin_returns_400` |
| R5 | Captura/PDF de REPUVE se lee con el mismo parser canónico | `backend/tests/test_repuve_screenshot_endpoint.py::test_screenshot_robado_parsed_via_canonical_parser`, `backend/tests/test_repuve_screenshot_endpoint.py::test_screenshot_requires_plate_or_vin`, `backend/tests/test_repuve_screenshot_endpoint.py::test_screenshot_validates_image_size_limit` |
| R6 | REPUVE capturado a mano reemplaza la consulta automática | `backend/tests/test_repuve_pipeline.py::test_repuve_manual_override_stolen`, `backend/tests/test_repuve_pipeline.py::test_repuve_manual_override_clean` |
| R7 | Preview: requiere placa o VIN; sin respuesta de REPUVE se topa en 50/amarillo y el resumen dice «pendiente» | `backend/tests/test_registros.py::test_preview_requires_plate_or_vin`, `backend/tests/test_registros.py::test_preview_without_repuve_is_capped_to_yellow_50`, `backend/tests/test_scan_plate.py::test_scan_plate_captcha_returns_yellow_capped_preview` |
| R8 | Preview: robado → rojo; limpio → puede ser verde; legal irregular se nombra en el resumen | `backend/tests/test_registros.py::test_preview_stolen_is_red_with_alert`, `backend/tests/test_registros.py::test_preview_clean_repuve_can_be_green`, `backend/tests/test_registros.py::test_preview_legal_irregular_is_called_out_in_summary`, `backend/tests/test_scan_plate.py::test_scan_plate_stolen_returns_red` |
| R9 | SAT: factura cancelada = bandera grave. «No coincide» (601: el folio existe con otro RFC u otro total) y «no encontrada» (602) son graves sólo si los datos salieron del QR; de una foto o a mano son media y piden el QR. Vigente no castiga | `backend/tests/test_registros.py::test_sat_cancelled_or_missing_invoice_is_high_flag`, `backend/tests/test_registros.py::test_sat_con_datos_dudosos_avisa_sin_acusar`, `backend/tests/test_registros.py::test_sat_valid_invoice_adds_no_flag`, `backend/tests/test_sat_verify.py::test_parse_cancelado`, `backend/tests/test_sat_verify.py::test_parse_no_coincide`, `backend/tests/test_sat_verify.py::test_parse_no_encontrado` |
| R10 | SAT: se pregunta por SOAP con los cuatro datos del QR; UUID o RFC inválido no sale a la red y un servicio caído no rompe el reporte | `backend/tests/test_sat_verify.py::test_verify_cfdi_calls_sat_endpoint`, `backend/tests/test_sat_verify.py::test_verify_cfdi_invalid_uuid_returns_error`, `backend/tests/test_sat_verify.py::test_un_rfc_con_formato_invalido_no_sale_a_la_red`, `backend/tests/test_sat_verify.py::test_verify_cfdi_handles_timeout`, `backend/tests/test_factura_punta_a_punta.py::test_el_sat_caido_no_detiene_la_entrega` |
| R11 | Factura vs anuncio: marca/modelo distintos = alta; año ±1 sin alerta, 2-3 media, >3 alta; VIN distinto = alta | `backend/tests/test_invoice_validator.py::test_make_mismatch_high`, `backend/tests/test_invoice_validator.py::test_model_mismatch_high`, `backend/tests/test_invoice_validator.py::test_year_diff_2_3_medium`, `backend/tests/test_invoice_validator.py::test_year_diff_more_than_3_high`, `backend/tests/test_invoice_validator.py::test_vin_mismatch_high` |
| R12 | Placas: una sola validación (5-7 alfanuméricos tras normalizar) para escáner, captura manual y REPUVE; acepta la primera y la última serie de automóviles de las 32 entidades y las demás configuraciones de la NOM-001-SCT-2-2016; el auto antiguo de 4 caracteres queda fuera por decisión | `backend/tests/test_formatos_reales.py::test_la_primera_y_la_ultima_serie_de_cada_entidad_son_placas_validas`, `backend/tests/test_formatos_reales.py::test_las_otras_configuraciones_de_la_tabla_c_son_placas_validas`, `backend/tests/test_formatos_reales.py::test_el_auto_antiguo_de_cuatro_caracteres_queda_fuera_por_decision`, `backend/tests/test_formatos_reales.py::test_la_captura_manual_usa_la_misma_validacion_que_repuve` |
| R13 | Factura: el QR manda sobre lo leído por IA, y sus datos viajan del escaneo al reporte pagado | `backend/tests/test_invoice_qr.py::test_encuentra_el_qr_dentro_de_la_foto`, `backend/tests/test_factura_punta_a_punta.py::test_del_qr_al_reporte_pagado`, `backend/tests/test_factura_punta_a_punta.py::test_la_camara_manda_el_texto_del_qr`, `backend/tests/test_factura_punta_a_punta.py::test_la_segunda_foto_completa_el_auto_sin_tocar_lo_del_qr` |
| R14 | El servidor no consulta REPUVE (`REPUVE_AUTO=false`): lo consulta el comprador y sube su resultado | `backend/tests/test_captura_y_anuncio.py::test_apagado_no_se_le_pregunta_a_repuve`, `backend/tests/test_captura_y_anuncio.py::test_encendido_si_se_le_pregunta` |
| R15 | Lo que el comprador subió de REPUVE llega al reporte pagado y dice de dónde salió; sólo vale con nuestro sello, vigente y del mismo auto | `backend/tests/test_captura_y_anuncio.py::test_la_captura_llega_al_reporte_pagado_y_dice_de_donde_salio`, `backend/tests/test_captura_y_anuncio.py::test_un_sello_falso_deja_la_consulta_pendiente`, `backend/tests/test_captura_y_anuncio.py::test_el_sello_de_un_auto_no_sirve_para_otro`, `backend/tests/test_captura_y_anuncio.py::test_un_sello_retocado_firmado_con_otra_llave_o_caducado_no_vale` |
| R16 | La captura de otro auto no se da por buena | `backend/tests/test_captura_y_anuncio.py::test_la_captura_de_otro_auto_no_se_da_por_buena`, `backend/tests/test_captura_y_anuncio.py::test_la_captura_del_mismo_auto_pasa` |

## 4. Puntaje y nivel de riesgo · `app/analyzers/scoring.py`

| # | Regla | Pruebas |
|---|---|---|
| S1 | Verde ≥ 70, amarillo 40-69, rojo < 40 (límites inclusivos) | `backend/tests/test_scoring.py::test_risk_level_boundaries` |
| S2 | Robado = -50 y rojo siempre (interruptor), sin sumar además la situación legal | `backend/tests/test_scoring.py::test_stolen_vehicle_drops_to_red`, `backend/tests/test_scoring.py::test_stolen_penalty_is_terminal_not_cumulative_with_legal` |
| S3 | Situación legal irregular = -25; REPUVE no consultado no castiga | `backend/tests/test_scoring.py::test_repuve_legal_irregular_penalty_25`, `backend/tests/test_scoring.py::test_repuve_not_queried_has_no_penalty` |
| S4 | Precio ≥ +30 % = -10; ≤ -30 % = -15 (umbrales inclusivos); sin precio justo no castiga | `backend/tests/test_scoring.py::test_price_thresholds_are_inclusive`, `backend/tests/test_scoring.py::test_price_without_fair_price_has_no_penalty`, `backend/tests/test_scoring.py::test_too_cheap_red_flag` |
| S5 | Fotos/descripción: alta -10 (tope 30), media -3 (tope 15), baja -1 (tope 5) | `backend/tests/test_scoring.py::test_high_findings_capped_at_30`, `backend/tests/test_scoring.py::test_medium_findings_3_each_capped_at_15`, `backend/tests/test_scoring.py::test_low_findings_capped` |
| S6 | Vendedor: alta -15 (tope 30), media -5 (tope 15), baja informativa | `backend/tests/test_scoring.py::test_seller_penalties_and_caps` |
| S7 | VIN: alta -25 (tope 50) y rojo siempre; media -8 (tope 16); baja informativa | `backend/tests/test_scoring.py::test_vin_penalties_and_caps`, `backend/tests/test_scoring.py::test_vin_high_alert_kill_switch_forces_red`, `backend/tests/test_scoring.py::test_vin_low_alert_no_kill_switch` |
| S8 | El puntaje nunca baja de 0 | `backend/tests/test_scoring.py::test_score_never_below_zero` |
| S9 | El resumen cierra con una recomendación según el riesgo | `backend/tests/test_scoring.py::test_populate_summary_includes_recommendation` |
| S10 | Paridad con el oráculo calculado a mano: coincidencia señal por señal (repuve, precio, fotos, descripción, vendedor, VIN), total, riesgo y cuadre 100 − suma = puntaje; controles negativos | `backend/tests/test_paridad_golden.py::test_el_puntaje_coincide_senal_por_senal_con_el_oraculo`, `backend/tests/test_paridad_golden.py::test_control_negativo_un_oraculo_alterado_produce_diferencias`, `backend/tests/test_paridad_golden.py::test_control_negativo_dos_errores_que_se_compensan_no_pasan` |
| S11 | Un reporte que se entrega sin la respuesta de REPUVE nunca sale en verde: 69/amarillo y lo dice; lo que ya estaba peor no mejora | `backend/tests/test_scoring.py::test_sin_la_respuesta_de_repuve_no_se_entrega_en_verde`, `backend/tests/test_scoring.py::test_lo_que_ya_estaba_peor_no_mejora_por_faltar_repuve` |

## 5. Análisis del anuncio

| # | Regla | Pruebas |
|---|---|---|
| A1 | Descripción: urgencia, vendedor en el extranjero, anticipo por envío de dinero y «no se puede ver» son banderas | `backend/tests/test_description_analyzer.py::test_seller_abroad_high`, `backend/tests/test_description_analyzer.py::test_advance_payment_western_union`, `backend/tests/test_description_analyzer.py::test_no_inspection_allowed`, `backend/tests/test_description_analyzer.py::test_classic_scam_has_high_severity_findings`, `backend/tests/test_formatos_reales.py::test_bandera_de_estafa_con_falta_de_ortografia`, `backend/tests/test_formatos_reales.py::test_control_un_anuncio_legitimo_no_levanta_banderas_graves` |
| A2 | Cuenta del vendedor < 30 días = alta, < 90 días = media | `backend/tests/test_seller_analyzer.py::test_new_account_under_30_days_is_high`, `backend/tests/test_seller_analyzer.py::test_new_account_under_90_days_is_medium` |
| A3 | Precio justo = mediana de comparables con tolerancias que se relajan si no hay suficientes | `backend/tests/test_price_estimator.py::test_estimate_returns_median_within_tolerance`, `backend/tests/test_price_estimator.py::test_estimate_relaxes_tolerance_when_strict_filter_empty`, `backend/tests/test_price_estimator.py::test_estimate_empty_pool`, `backend/tests/test_paridad_golden.py::test_el_precio_justo_coincide_con_el_oraculo`, `backend/tests/test_paridad_golden.py::test_el_precio_justo_llega_al_puntaje_con_el_castigo_del_oraculo` |
| A4 | Foto reciclada de otro anuncio (pHash cercano, distinto anuncio) se detecta | `backend/tests/test_photo_dedup.py::test_match_found_with_different_listing_hash`, `backend/tests/test_photo_dedup.py::test_no_match_with_same_listing_hash`, `backend/tests/test_photo_dedup.py::test_no_match_when_hamming_too_high` |
| A5 | EXIF: edición con software o foto vieja frente a un anuncio reciente se señalan | `backend/tests/test_exif_analyzer.py::test_analyze_batch_detects_photoshop_edit`, `backend/tests/test_exif_analyzer.py::test_analyze_batch_old_photo_vs_recent_listing` |
| A6 | Sin comparables dentro de ±5 años no hay precio justo ni castigo (antes se usaba todo el inventario: un 2008 salía «-70 %») | `backend/tests/test_paridad_golden.py::test_el_precio_justo_coincide_con_el_oraculo`, `backend/tests/test_paridad_golden.py::test_control_negativo_el_oraculo_del_precio_no_es_vacio` |
| A7 | El precio escrito se lee con separadores de miles, centavos, mil/k/millones/mdp y «a tratar»; un precio en dólares no entra como pesos | `backend/tests/test_formatos_reales.py::test_precio_escrito_en_el_anuncio`, `backend/tests/test_formatos_reales.py::test_los_lectores_de_precio_de_los_marketplaces_no_multiplican_por_cien`, `backend/tests/test_formatos_reales.py::test_un_precio_en_dolares_no_entra_como_pesos`, `backend/tests/test_formatos_reales.py::test_la_ficha_de_mercado_libre_con_centavos_en_itemprop` |
| A8 | El texto de cualquier anuncio se revisa gratis con las mismas reglas del reporte, y llega al reporte pagado | `backend/tests/test_captura_y_anuncio.py::test_el_texto_de_un_anuncio_se_revisa_gratis`, `backend/tests/test_captura_y_anuncio.py::test_lo_copiado_del_anuncio_llega_al_reporte_pagado` |
| A9 | Lo que pone cualquier anuncio honesto («sin adeudos», «enganche de…», «sólo WhatsApp») es informativo, no alarma; pedir dinero antes sí | `backend/tests/test_captura_y_anuncio.py::test_decir_que_no_debe_nada_se_comprueba_pero_no_es_sospecha`, `backend/tests/test_captura_y_anuncio.py::test_lo_que_pone_cualquier_anuncio_honesto_no_alarma`, `backend/tests/test_captura_y_anuncio.py::test_pedir_dinero_antes_si_alarma` |

## 6. Estados

| # | Regla | Pruebas |
|---|---|---|
| E1 | Todo estado de pago tiene fila en las tablas de transición | `backend/tests/test_estados.py::test_every_status_has_a_transition_row` |
| E2 | Pago único: pending → paid/failed/refunded; failed → pending/paid (reintento); paid → refunded | `backend/tests/test_estados.py::test_payment_valid_transitions`, `backend/tests/test_estados.py::test_webhook_failed_then_approved_retry_is_accepted`, `backend/tests/test_estados.py::test_webhook_paid_to_refunded_is_accepted`, `backend/tests/test_payments.py::test_webhook_payment_approved_updates_status` |
| E3 | Inválidas: paid → pending/failed (webhook atrasado de otro intento) y todo desde refunded; se ignoran con 200 sin encolar el pipeline | `backend/tests/test_estados.py::test_payment_invalid_transitions`, `backend/tests/test_estados.py::test_webhook_stale_attempt_cannot_unpay_a_paid_payment`, `backend/tests/test_estados.py::test_webhook_refunded_is_terminal` |
| E4 | Webhook duplicado = no-op idempotente | `backend/tests/test_estados.py::test_same_status_is_not_a_transition`, `backend/tests/test_payments.py::test_webhook_idempotent_duplicate_does_nothing`, `backend/tests/test_subscribe.py::test_webhook_preapproval_idempotent_duplicate`, `backend/tests/pg/test_concurrencia_pg.py::test_dos_entregas_simultaneas_del_webhook_encolan_el_pipeline_una_vez`, `backend/tests/pg/test_concurrencia_pg.py::test_compare_and_set_solo_deja_pasar_una_transicion` |
| E5 | Suscripción: pending → paid/failed; paid → pending (pausa)/failed (cancelación); cancelada es terminal | `backend/tests/test_estados.py::test_subscription_transitions`, `backend/tests/test_estados.py::test_subscription_pause_moves_paid_to_pending`, `backend/tests/test_estados.py::test_subscription_cancelled_cannot_be_reauthorized`, `backend/tests/test_subscribe.py::test_webhook_preapproval_authorized_marks_payment_paid` |
| E6 | Reporte: preview → unlocked sólo con pago en paid; unlocked no vuelve a correr el pipeline | `backend/tests/test_estados.py::test_unlock_requires_paid_payment`, `backend/tests/test_estados.py::test_unlock_preview_to_unlocked_runs_pipeline`, `backend/tests/test_estados.py::test_unlock_already_unlocked_does_not_rerun_pipeline`, `backend/tests/test_scan_plate.py::test_checkout_with_already_unlocked_report_returns_409` |
| E7 | Pagos acreditados sin reporte tras un reinicio se re-encolan (ventana de 30 min, sin suscripciones) | `backend/tests/test_orphan_recovery.py::test_recover_finds_orphan_paid_payment_without_report`, `backend/tests/test_orphan_recovery.py::test_recover_skips_payment_outside_window`, `backend/tests/test_orphan_recovery.py::test_recover_skips_subscription_tiers`, `backend/tests/test_invariantes_entre_corridas.py::test_tras_un_reinicio_se_reencola_el_pago_cuyo_preview_no_se_desbloqueo`, `backend/tests/test_invariantes_entre_corridas.py::test_tras_un_reinicio_no_se_reencola_el_pago_ya_desbloqueado`, `backend/tests/pg/test_consultas_pg.py::test_recuperacion_tras_reinicio_con_timestamptz_y_not_in` |
| E8 | Reporte en caché 24 h por anuncio; vencido se recalcula | `backend/tests/test_report_generator.py::test_cache_hit_for_repeated_listing`, `backend/tests/test_report_generator.py::test_cache_expired_re_runs_pipeline`, `backend/tests/test_invariantes_entre_corridas.py::test_la_cache_no_reusa_un_reporte_de_otras_reglas`, `backend/tests/test_invariantes_entre_corridas.py::test_la_cache_reusa_el_reporte_de_las_mismas_reglas` |
| E9 | El reporte completo del flujo sin preview nace `unlocked` y el sondeo del comprador lo entrega | `backend/tests/test_invariantes_entre_corridas.py::test_el_reporte_sin_preview_nace_desbloqueado_y_el_sondeo_lo_entrega`, `backend/tests/pg/test_concurrencia_pg.py::test_dos_generaciones_del_mismo_pago_dejan_un_solo_reporte` |
| E10 | El pago se guarda antes de encolar su entrega: el webhook deja el reporte generado, sin simular la tarea | `backend/tests/test_entrega_tras_pago.py::test_el_webhook_entrega_el_reporte_sin_simular_la_tarea` |
| E11 | Si no se puede consultar a MP, el webhook (pago y suscripción) contesta 503 para que MP reintente; nunca 200 | `backend/tests/test_conciliacion.py::test_si_no_se_pudo_consultar_a_mp_el_aviso_pide_reintento` |
| E12 | Conciliación al arrancar, cada 10 min y con el comprador esperando (freno de 20 s): pagos sin acreditar de 5 min a 7 días, con la misma máquina de estados y la misma verificación de monto que el webhook | `backend/tests/test_conciliacion.py::test_rescata_un_pago_acreditado_que_nunca_tuvo_aviso`, `backend/tests/test_conciliacion.py::test_con_preview_ligado_desbloquea_ese_reporte`, `backend/tests/test_conciliacion.py::test_solo_consulta_los_de_5_minutos_a_7_dias_sin_acreditar`, `backend/tests/test_conciliacion.py::test_misma_verificacion_de_monto_que_el_aviso`, `backend/tests/test_conciliacion.py::test_ignora_pagos_de_otra_referencia`, `backend/tests/test_conciliacion.py::test_si_mp_falla_en_uno_sigue_con_los_demas`, `backend/tests/test_conciliacion.py::test_entre_varios_intentos_manda_el_acreditado`, `backend/tests/test_conciliacion.py::test_consultar_un_pago_pendiente_pregunta_a_mp_con_freno_de_20_s`, `backend/tests/test_conciliacion.py::test_una_vuelta_que_truena_no_apaga_la_conciliacion` |
| E13 | Webhook, conciliación y recuperación a la vez entregan una sola vez | `backend/tests/test_conciliacion.py::test_aviso_y_conciliacion_a_la_vez_entregan_una`, `backend/tests/test_conciliacion.py::test_la_recuperacion_no_reencola_una_entrega_que_sigue_corriendo`, `backend/tests/pg/test_concurrencia_pg.py::test_el_aviso_y_la_conciliacion_a_la_vez_entregan_una_sola_vez` |

## 7. Pagos, acceso y datos personales

| # | Regla | Pruebas |
|---|---|---|
| P1 | Webhook de MP con firma HMAC válida y dentro de la ventana; si no, 401 | `backend/tests/test_payments.py::test_webhook_with_secret_invalid_signature_returns_401`, `backend/tests/test_payments.py::test_webhook_with_secret_missing_signature_returns_401`, `backend/tests/test_payments.py::test_webhook_replay_window_rejects_old_signature`, `backend/tests/test_payments.py::test_webhook_with_secret_tampered_payment_id_returns_401` |
| P2 | Monto reportado por MP distinto al cobrado (tolerancia 0.01) = no se acredita | `backend/tests/test_estados.py::test_webhook_amount_mismatch_does_not_mark_paid`, `backend/tests/test_estados.py::test_webhook_amount_within_tolerance_is_paid` |
| P3 | Precio por reporte: básico 49, premium 99. Los planes mensuales están fuera de venta: contratarlos responde 410 y no crea ningún cobro | `backend/tests/test_payments.py::test_checkout_premium_tier_charges_99`, `backend/tests/test_subscribe.py::test_planes_mensuales_fuera_de_venta`, `backend/tests/test_subscribe.py::test_subscribe_basic_tier_rejected` |
| P4 | Consultar un pago exige el token de sondeo de ESE pago | `backend/tests/test_payments.py::test_payment_status_without_token_returns_401`, `backend/tests/test_payments.py::test_payment_status_with_token_for_other_payment_returns_401` |
| P5 | Enlace mágico de un solo uso, con vencimiento y consumo atómico | `backend/tests/test_auth.py::test_verify_consumes_token_single_use`, `backend/tests/test_auth.py::test_verify_expired_token_returns_401`, `backend/tests/test_auth.py::test_verify_atomic_consume_returns_401_when_hash_already_cleared`, `backend/tests/pg/test_enlace_magico_pg.py::test_el_enlace_magico_se_consume_una_sola_vez_aunque_lleguen_dos_a_la_vez`, `backend/tests/pg/test_enlace_magico_pg.py::test_dos_solicitudes_de_enlace_de_un_correo_nuevo_no_dan_500` |
| P6 | Placa, VIN y correo del pago se guardan cifrados (Fernet) | `backend/tests/test_crypto.py::test_payment_persists_pii_encrypted_in_db`, `backend/tests/test_crypto.py::test_encrypt_is_non_deterministic` |
| P7 | Límite de solicitudes por IP en endpoints públicos (salud exenta) | `backend/tests/test_rate_limit.py::test_request_link_rate_limit_blocks_after_5`, `backend/tests/test_rate_limit.py::test_health_endpoint_not_rate_limited` |
| P8 | Descarga de fotos sin SSRF (IPs privadas y metadatos de nube bloqueados) | `backend/tests/test_photo_fetcher.py::test_check_url_safe_rejects_unsafe`, `backend/tests/test_photo_fetcher.py::test_fetch_photos_skips_unsafe_urls` |
| P9 | Producción no arranca con JWT_SECRET de ejemplo/corto ni sin FERNET_KEY o MP_WEBHOOK_SECRET | `backend/tests/test_config_produccion.py::test_production_rejects_missing_or_placeholder_secrets`, `backend/tests/test_config_produccion.py::test_non_production_does_not_require_secrets`, `backend/tests/test_config_produccion.py::test_production_rejects_development_destinations` |
| P10 | Correo del comprador ≤ 254 caracteres (RFC 5321): uno más largo es 422, no un 500 de PostgreSQL; el más largo válido cabe cifrado | `backend/tests/pg/test_consultas_pg.py::test_correo_del_comprador_demasiado_largo_se_rechaza_con_422_y_no_con_500`, `backend/tests/pg/test_consultas_pg.py::test_el_correo_valido_mas_largo_cabe_cifrado_en_su_columna` |
| P11 | Tablero: «Reportes en rojo/amarillo/verde» cuenta los niveles que escribe el pipeline (green/yellow/red) | `backend/tests/test_dashboard.py::test_dashboard_aggregates_mixed_risk_reports`, `backend/tests/pg/test_consultas_pg.py::test_tablero_cuenta_por_nivel_de_riesgo_con_los_valores_del_pipeline` |
| P12 | El análisis completo no se entrega sin pago: `POST /api/analyze` responde 404 salvo con `OPERATOR_KEY` (vacía = cerrada) | `backend/tests/test_analyze_stub.py::test_analyze_no_existe_sin_clave_configurada`, `backend/tests/test_analyze_stub.py::test_analyze_rechaza_una_clave_equivocada`, `backend/tests/test_analyze_stub.py::test_analyze_no_se_anuncia_en_el_esquema_publico` |
| P13 | El PDF sale del reporte pagado guardado en la base, con el token de ESE pago; no se puede fabricar uno con JSON propio | `backend/tests/test_pdf_de_reporte_pagado.py::test_pdf_del_reporte_pagado`, `backend/tests/test_pdf_de_reporte_pagado.py::test_no_se_puede_fabricar_un_reporte_con_json_propio`, `backend/tests/test_pdf_de_reporte_pagado.py::test_pdf_exige_el_token_de_ese_pago_y_un_reporte_desbloqueado` |
| P14 | El seguimiento no lleva datos del comprador ni del auto, se apaga sin `MAQUINA_URL` y nunca frena ni rompe el cobro (navegador: `frontend/src/lib/__tests__/seguimiento.test.js`) | `backend/tests/test_seguimiento.py::test_contrato_del_aviso`, `backend/tests/test_seguimiento.py::test_nunca_salen_datos_del_comprador_ni_del_auto`, `backend/tests/test_seguimiento.py::test_apagado_sin_direccion`, `backend/tests/test_seguimiento.py::test_una_base_caida_o_lenta_no_frena_ni_rompe`, `backend/tests/test_seguimiento.py::test_el_id_de_visita_viaja_con_el_pago_y_uno_raro_no_cuesta_la_venta` |
| P15 | Mercado Pago regresa al dominio donde se compró (sólo los nuestros): la llave que abre el reporte vive en el navegador por dominio | `backend/tests/test_payments.py::test_mercado_pago_regresa_al_dominio_donde_se_compro` |

## 8. Operación

| # | Regla | Pruebas |
|---|---|---|
| O1 | La detección de Chromium mira sólo el directorio que usará Playwright | `backend/tests/test_playwright_bootstrap.py::test_browsers_path_defined_ignores_home_cache`, `backend/tests/test_playwright_bootstrap.py::test_default_path_is_home_cache_when_env_unset` |
| O2 | El auto-install de Chromium no bloquea el arranque y se apaga con `PLAYWRIGHT_AUTO_INSTALL=false` | `backend/tests/test_playwright_bootstrap.py::test_ensure_chromium_dispatches_install_when_missing`, `backend/tests/test_playwright_bootstrap.py::test_ensure_chromium_respects_auto_install_switch`, `backend/tests/test_playwright_bootstrap.py::test_ensure_chromium_swallows_unexpected_errors` |
| O3 | La build de Chromium esperada coincide con el Playwright fijado | `backend/tests/test_playwright_bootstrap.py::test_expected_build_matches_installed_playwright` |
| O4 | Migraciones de cero a head en PostgreSQL sin deriva contra los modelos; cada `downgrade -1` corre y vuelve; el cifrado de PII ida y vuelta con datos; el índice único se niega a correr sobre duplicados | `backend/tests/pg/test_migraciones_pg.py::test_de_cero_a_head_el_esquema_es_el_de_los_modelos`, `backend/tests/pg/test_migraciones_pg.py::test_cada_migracion_baja_y_vuelve_a_subir`, `backend/tests/pg/test_migraciones_pg.py::test_cifrado_de_pii_con_datos_reales_ida_y_vuelta`, `backend/tests/pg/test_migraciones_pg.py::test_el_indice_unico_de_pago_se_niega_a_migrar_sobre_duplicados_sin_tocarlos` |
| O5 | Ninguna llamada a Claude manda `temperature`/`top_p`/`top_k` (400 con la API 2026-10-21) | `backend/tests/test_api_claude_sin_muestreo.py::test_ninguna_llamada_a_claude_manda_parametros_de_muestreo`, `backend/tests/test_api_claude_sin_muestreo.py::test_ningun_archivo_de_la_app_menciona_parametros_de_muestreo`, `backend/tests/test_api_claude_sin_muestreo.py::test_control_el_doble_ve_un_parametro_colado_por_extra_body` |
| O6 | Configuración por ambiente: ningún destino de desarrollo en producción ni de producción en local; el preview no puede hablar con la API de producción | `backend/tests/test_ambientes.py::test_el_repo_no_tiene_cruces_entre_ambientes`, `backend/tests/test_ambientes.py::test_control_negativo_cada_cruce_se_detecta`, `backend/tests/test_ambientes.py::test_el_preview_no_puede_hablar_con_la_api_de_produccion` |

## 8 bis. Revisión de un auto en el celular · `frontend/src/lib/`

Las reglas finas se prueban en `semaforo.test.js` (tabla de casos y las 256 combinaciones de los esenciales),
`expediente.test.js`, `leerAnuncio.test.js` y `revision.test.jsx`; aquí, el recorrido que las junta en el navegador.

| # | Regla | Pruebas |
|---|---|---|
| G1 | Semáforo: rojo > amarillo > gris > verde; sin los 4 esenciales no hay verde; lo que no se sabe se dice | `e2e/test_revision.py::test_del_anuncio_al_verde`, `e2e/test_revision.py::test_no_y_no_pude_ver` |
| G2 | Una alerta comprobada no se quita contestando «sí»; lo que decía el anuncio deja de contar cuando se confirma en persona | `e2e/test_revision.py::test_del_anuncio_al_verde` |
| G3 | Los autos se guardan en el teléfono, sobreviven a recargar y una placa nueva no hereda lo de la anterior | `e2e/test_revision.py::test_del_anuncio_al_verde`, `e2e/test_revision.py::test_no_y_no_pude_ver` |
| G4 | Ningún botón truena, deja la pantalla vacía, la desborda a 360 px o mide menos de 40 px | `e2e/test_revision.py::test_todos_los_botones_de` |

## 9. Invariantes entre corridas

Lo que se escapa aunque cada corrida pase sus pruebas: comparan DOS corridas del mismo análisis. La concurrencia se
prueba en PostgreSQL real, con el entrelazado forzado por candados (sin `sleep`).

| # | Invariante | Pruebas |
|---|---|---|
| I1 | La versión del modelo de reglas es la huella del código de analizadores y pipeline + modelo de visión: cambia si cambia un umbral o el modelo, no depende del orden | `backend/tests/test_invariantes_entre_corridas.py::test_la_version_de_reglas_mira_el_codigo_de_los_analizadores`, `backend/tests/test_invariantes_entre_corridas.py::test_cambiar_un_umbral_cambia_la_version_de_reglas`, `backend/tests/test_invariantes_entre_corridas.py::test_cambiar_el_modelo_de_vision_cambia_la_version_y_el_orden_no` |
| I2 | La llave de la caché de 24 h incluye la versión de reglas: no reusa reportes de otras reglas y sí los de las mismas | `backend/tests/test_invariantes_entre_corridas.py::test_la_cache_no_reusa_un_reporte_de_otras_reglas`, `backend/tests/test_invariantes_entre_corridas.py::test_la_cache_reusa_el_reporte_de_las_mismas_reglas`, `backend/tests/test_report_generator.py::test_cache_expired_re_runs_pipeline` |
| I3 | Un reporte entregado no se recalcula con reglas nuevas en silencio: conserva JSON, puntaje y versión; el análisis nuevo es otro registro | `backend/tests/test_invariantes_entre_corridas.py::test_un_reporte_entregado_no_se_recalcula_con_reglas_nuevas`, `backend/tests/test_invariantes_entre_corridas.py::test_la_cache_no_reusa_un_reporte_de_otras_reglas` |
| I4 | Repetir el análisis del mismo pago no duplica: un pago tiene a lo más un reporte (índice único), también si dos corridas compiten | `backend/tests/test_report_generator.py::test_idempotent_returns_existing_report`, `backend/tests/pg/test_concurrencia_pg.py::test_dos_generaciones_del_mismo_pago_dejan_un_solo_reporte`, `backend/tests/pg/test_concurrencia_pg.py::test_el_indice_unico_rechaza_un_segundo_reporte_del_mismo_pago` |
| I5 | Reenviar el webhook no re-encola: la transición es compare-and-set y sólo una entrega gana (con control negativo de la asignación simple) | `backend/tests/pg/test_concurrencia_pg.py::test_dos_entregas_simultaneas_del_webhook_encolan_el_pipeline_una_vez`, `backend/tests/pg/test_concurrencia_pg.py::test_compare_and_set_solo_deja_pasar_una_transicion`, `backend/tests/pg/test_concurrencia_pg.py::test_control_la_asignacion_simple_del_orm_no_ve_la_carrera` |
| I6 | Reprocesar tras un reinicio no reduce lo resuelto: re-encola el pago con preview sin desbloquear y no toca el ya desbloqueado | `backend/tests/test_invariantes_entre_corridas.py::test_tras_un_reinicio_se_reencola_el_pago_cuyo_preview_no_se_desbloqueo`, `backend/tests/test_invariantes_entre_corridas.py::test_tras_un_reinicio_no_se_reencola_el_pago_ya_desbloqueado` |
| I7 | El mismo correo pedido dos veces a la vez crea un usuario y manda un correo | `backend/tests/pg/test_enlace_magico_pg.py::test_dos_solicitudes_de_enlace_de_un_correo_nuevo_no_dan_500` |

## 10. Cifras de control (25-nov-2026)

| Qué | Cifra | Dónde |
|---|---|---|
| Puntaje contra el oráculo calculado a mano | 24 casos · 144 de 144 señales · 24 de 24 totales y riesgos | `backend/tests/golden/score_golden.json` |
| Precio justo contra el oráculo | 10 de 10 casos (justo, p10, p90, delta, n) y 10 de 10 castigos en el puntaje | `backend/tests/golden/precio_justo_golden.json` |
| Placas NOM-001-SCT-2-2016 | 32 entidades × primera y última serie + 8 configuraciones de la Tabla C | `backend/tests/fixtures/placas_nom_001_sct_2_2016.json` |
| VIN publicados | 4 con su dígito (49 CFR 565.15(c)(5) y literatura) + 2 europeos sin dígito norteamericano | `backend/tests/fixtures/vin_publicados.json` |
| Precios escritos / banderas con faltas | 17 variantes de precio · 10 banderas con falta de ortografía + 3 anuncios legítimos sin banderas graves | `backend/tests/test_formatos_reales.py` |
| Defectos reproducidos y corregidos en esta ronda | 12, cada uno con su prueba de regresión (mensajes de commit de la rama `calidad/aportes-25nov`) | — |
| Pruebas | backend 944 (antes 723) · PostgreSQL 16 · E2E 14 escenarios + 1 comprobación · front 72 | CI: `pruebas`, `integracion-pg`, `e2e`, `front` |

## 11. Configuración por ambiente

`python backend/scripts/ambientes.py` (corre en el CI) imprime esta tabla desde las fuentes reales y falla si un
destino cruza de lado. Al arrancar, `Settings` rechaza en producción CORS/enlaces con localhost o sin TLS,
comodines, SQLite y credenciales `TEST-` de Mercado Pago (P9, O6).

| | local | preview (Vercel) | producción |
|---|---|---|---|
| API que usa el front | proxy de Vite → `http://localhost:3009` (`VITE_API_BASE` vacío) | la CSP sólo admite `https://verificarro-api.onrender.com` | la misma (CSP de `vercel.json`; `VITE_API_BASE` en el panel de Vercel) |
| CORS de la API | `http://localhost:5173` | no hay API de preview; el CORS de producción no admite orígenes de preview | `verificarro.vercel.app`, `verificarro.mx`, `www.verificarro.mx` |
| Enlace del correo / regreso de MP | `http://localhost:5173/...` | — | `https://verificarro.vercel.app/...` (origen admitido por CORS) |
| Base de datos | SQLite local | — | PostgreSQL de Render (`verificarro-db`) |
| Correo | sin SMTP: el enlace se imprime en consola | — | SMTP del panel · remitente `hola@verificarro.mx` |
| Sentry | apagado (`SENTRY_DSN` vacío) | la CSP admite `*.sentry.io` | no declarado en `render.yaml`: se carga en el panel si existe |
| Seguimiento en vivo | apagado (`MAQUINA_URL` y `VITE_MAQUINA_URL` vacías) | igual que producción si la variable está en el panel | https obligatorio; el origen debe estar en la CSP o el build se detiene |
| Mercado Pago | credenciales `TEST-` | — | credenciales del panel (`TEST-` se rechaza al arrancar) |

## 12. E2E por rol (escenarios dorados)

Matriz `e2e/matriz.json` (pantalla × función × rol), modo lectura contra el stack local con base migrada y sembrada
desde el oráculo; los servicios externos apuntan a un doble que debe terminar sin llamadas. Evidencia por escenario
en `e2e/evidencia/` (artefacto del job `e2e`).

| # | Rol · pantalla · función | Pruebas |
|---|---|---|
| U1 | Anónimo: inicio, precios de los 2 planes, tablero protegido, pagos fallido/pendiente, privacidad y términos (E01-E03, E11-E14) | `e2e/test_escenarios_dorados.py::test_escenario_dorado` |
| U2 | Comprador: resumen del tablero (rojos 2, promedio 59, gastado $98), filas como multiconjunto, sin plan mensual (E04-E06) | `e2e/test_escenarios_dorados.py::test_escenario_dorado` |
| U3 | Lotero: plan Dealer activo, 1 / 500 reportes (E07) | `e2e/test_escenarios_dorados.py::test_escenario_dorado` |
| U4 | Comprador tras pagar: reporte 47 PRECAUCIÓN del oráculo G24, pago pendiente, sin token no se entrega (E08-E10) | `e2e/test_escenarios_dorados.py::test_escenario_dorado` |
| U5 | Modo lectura: ningún escenario llamó a Claude ni a REPUVE | `e2e/test_escenarios_dorados.py::test_lectura_no_llamo_a_servicios_externos` |

## Observaciones abiertas (no se cambiaron)

- **Situación legal irregular queda en verde.** Castiga 25 puntos (100 → 75) y 75 es verde; sólo robo y
  alertas altas de VIN son interruptores a rojo. El resumen del preview sí la nombra (R8). Decidir si debe
  ser interruptor a amarillo es una decisión de producto.
- **Pausa y «pending» de una suscripción se mapean igual** (PENDING): un webhook atrasado «pending» puede
  regresar una suscripción autorizada a pendiente. MP no distingue ambos casos en nuestro mapeo actual.
- **Prefijo «KL» de la tabla WMI** tiene 2 caracteres y nunca coincide con un WMI de 3; con sólo 2 entradas
  «KL*» tampoco aplica el respaldo por prefijo (V9). Efecto: marca desconocida, sin alarma.
- **Estafa clásica sin robo queda en amarillo.** Barato −40 %, vendedor «en el extranjero» que pide anticipo y cuenta
  nueva suman 53 → 47, amarillo (caso G24 del oráculo). Ninguna de esas señales es interruptor a rojo; decidirlo es
  de producto.
- **Desde el tablero no se abre un reporte.** No hay un endpoint para leerlo por id con verificación de dueño (no se
  agregó: decide qué ve quién). Las filas ya no son ligas y dicen que el reporte está en el correo; en el teléfono
  donde se compró se abre desde el auto.
- **Registros anteriores del flujo sin preview.** Antes de esta rama nacían con status `preview`; si alguno de un pago
  acreditado cae en la ventana de 30 min al desplegar, la recuperación lo tratará como preview y re-ejecutará el
  pipeline. Para revisarlo antes: `SELECT r.id FROM reports r JOIN payments p ON p.id = r.payment_id WHERE
  r.status = 'PREVIEW' AND p.status = 'PAID' AND p.paid_at > now() - interval '30 minutes'`.
- **Sentry de la API no está declarado en `render.yaml`.** Si no se cargó en el panel, producción corre sin reporte
  de errores (no es un cruce de ambiente; se deja anotado).
