import ast
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "configs" / "formal_production_contract.json"
DELIVER = ROOT / "scripts" / "deliver_accounts.py"


def source_has_function_call(function_name: str, needle: str) -> bool:
    source = DELIVER.read_text(encoding="utf-8-sig")
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == function_name:
            segment = ast.get_source_segment(source, node) or ""
            return needle in segment
    return False


def main() -> int:
    contract = json.loads(CONTRACT.read_text(encoding="utf-8"))
    render = contract["render_export_contract"]
    deliver_source = DELIVER.read_text(encoding="utf-8-sig")
    cases = [
        {
            "name": "beidou_aligned_export_contract_enabled",
            "ok": render["delivery_cover_jpeg_required_before_export"]
            and render["delivery_cover_jpeg_generation_independent_of_publish_copy"]
            and render["misdirected_export_recovery_must_accept_valid_target_when_temp_source_is_locked"]
            and render["locked_temp_source_cleanup_failure_after_valid_target_is_non_export_blocking"]
            and render["successful_exports_plus_cleanup_only_failure_requires_cleanup_repair_not_reexport"]
            and render["cleanup_only_repair_must_not_create_new_jianying_drafts"]
            and render["cleanup_only_repair_must_not_call_jianying_exporter"]
            and render["cleanup_only_repair_allowed_when_all_requested_mp4s_pass_current_qa"]
            and render["passed_current_qa_mp4s_must_be_preserved_during_cleanup_repair"]
            and render["routine_export_recovery_must_not_depend_on_computer_use"]
            and render["computer_use_for_routine_jianying_export_forbidden"]
            and render["computer_use_allowed_only_for_user_visible_diagnosis_or_true_external_blocker"]
            and render["export_controller_must_probe_jianying_ui_state_when_output_is_missing"]
            and render["export_controller_must_close_success_popup_after_live_recovery"]
            and render["lost_export_window_must_fail_fast_with_log_instead_of_waiting_full_timeout"]
            and render["valid_misdirected_mp4_recovery_must_wait_briefly_for_exporter_to_release_ui_before_termination"]
            and render["export_success_popup_or_locked_temp_after_valid_mp4_is_cleanup_work_not_manual_export_work"]
            and render["jianying_export_hang_must_record_stable_error_code_before_retry_or_repair"]
            and render["residual_temp_export_directories_must_be_removed_after_valid_target_mp4_is_secured"],
        },
        {
            "name": "export_uses_live_polling_not_blocking_run_only",
            "ok": source_has_function_call("export_draft", "subprocess.Popen")
            and source_has_function_call("export_draft", "proc.poll()")
            and source_has_function_call("export_draft", "live_recovery:")
            and source_has_function_call("export_draft", "proc.terminate()")
            and source_has_function_call("export_draft", "jianying_export_ui_probe")
            and source_has_function_call("export_draft", "close_jianying_export_success_popup")
            and source_has_function_call("export_draft", "exporter_lost_export_window"),
        },
        {
            "name": "misdirected_locked_source_is_non_export_blocking",
            "ok": source_has_function_call(
                "recover_misdirected_export",
                "recovered_misdirected_export_copy_exists_source_locked",
            )
            and source_has_function_call("recover_misdirected_export", "except PermissionError"),
        },
        {
            "name": "cleanup_only_repair_preserves_passed_exports",
            "ok": "def repair_cleanup_only_delivery" in deliver_source
            and "repair_cleanup_only_delivery(drama, account, selected_video_ids)" in deliver_source
            and not source_has_function_call("repair_cleanup_only_delivery", "deliver_one(")
            and not source_has_function_call("repair_cleanup_only_delivery", "export_draft(")
            and source_has_function_call("repair_cleanup_only_delivery", "cleanup_completed_drafts"),
        },
    ]
    failed = [case for case in cases if not case["ok"]]
    print(json.dumps({"status": "passed" if not failed else "failed", "cases": cases}, ensure_ascii=False, indent=2))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
