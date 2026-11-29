"""
Check that the recorded sample run in ``data/sample_run_cache`` still replays without any API key.

If a prompt, a model setting or a sample interview changes, the recorded
replies no longer match and this test fails. The fix is to record the sample
run again with ``python scripts/run_full_sample_flow.py --record-directory data/sample_run_cache``.
"""

from evidence_ledger import app_support
from evidence_ledger import language_model
from evidence_ledger import pipeline



def test_the_recorded_sample_analysis_replays_without_any_api_key(tmp_path):

    language_model_client = language_model.LanguageModelClient(
        client_parameters = {
            "api_key_environment_variable": "EVIDENCE_LEDGER_KEY_THAT_IS_NEVER_SET",
            "cache_directory": str(tmp_path / "empty_cache"),
            "read_only_cache_directories": [str(app_support.SAMPLE_CACHE_DIRECTORY)],
            "is_cache_write_enabled": False
        }
    )
    evidence_pipeline = pipeline.EvidenceLedgerPipeline(language_model_client = language_model_client)

    analysis_result = evidence_pipeline.analyse_interviews(interviews = app_support.load_sample_interviews())

    assert analysis_result.trace
    assert all(trace_entry.is_cache_hit for trace_entry in analysis_result.trace)
    assert len(analysis_result.themes) >= 5
    assert all(evidence_item.is_verified for evidence_item in analysis_result.evidence)
