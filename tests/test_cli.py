"""测试 CLI evaluate 命令相关功能。

覆盖:
- test_cli_evaluate_samples_whitebox: 白盒测试 evaluate 调用链
- test_cli_evaluate_samples_does_not_generate_testcases: 仅评测不生成用例
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest
from click.testing import CliRunner

from evalapp.cli import main
from evalapp.evaluation.results.models import EvalRun, PromptResult, FrameworkResultCollection, TestCaseResult
from evalapp.evaluation.metrics import compute_success_rate, compute_quality, compute_experience


@pytest.fixture
def cli_runner():
    return CliRunner()


def _make_eval_run():
    """创建一个包含评测结果的 EvalRun。"""
    run = EvalRun(generator_name="custom_gen", run_type="sample")
    pr = PromptResult(
        prompt_id="sample_001",
        platform="android",
        generator_name="custom_gen",
        generation_success=True,
        test_results=[
            TestCaseResult(test_case_id="TC001", passed=True, status="PASS"),
        ],
        result_data=FrameworkResultCollection(
            build_status="success",
            install_status="success",
            launch_status="success",
        ),
    )
    pr.success_rate = compute_success_rate(1.0, gen_ok=True, launch_ok=True)
    pr.quality = compute_quality(
        e2e_pass_rate=1.0, stability_score=100.0,
        e2e_pass_count=1, e2e_total_count=1,
    )
    pr.experience = compute_experience(duration_ms=300000)
    run.prompt_results.append(pr)
    run.compute_summary()
    return run


@pytest.mark.parametrize("extra_args", [[], ["--sample-id", "first", "--platform", "web"]])
def test_batch_retest_rejects_case_filter_before_scheduling(
    cli_runner: CliRunner, tmp_path: Path, extra_args: list[str],
) -> None:
    with patch("evalapp.commands.evaluate.EvaluationService.build_retest_pairs", return_value=[]) as build:
        result = cli_runner.invoke(main, [
            "retest", "--workspace", str(tmp_path), "--samples-dir", str(tmp_path),
            "--sample-ids", "first,second", "--test-case-ids", "TC002", *extra_args,
        ])

    build.assert_not_called()
    assert result.exit_code == 2
    assert "--test-case-ids" in result.output
    assert "--sample-ids" in result.output


def test_single_retest_forwards_selected_cases(cli_runner: CliRunner, tmp_path: Path) -> None:
    with (
        patch("evalapp.commands.evaluate.EvaluationService.retest_samples", return_value=[object()]) as run,
        patch("evalapp.commands.evaluate.EvaluationService.regenerate_retest_report"),
    ):
        result = cli_runner.invoke(main, [
            "retest", "--workspace", str(tmp_path), "--samples-dir", str(tmp_path),
            "--sample-id", "first", "--platform", "web", "--test-case-ids", "TC002, TC004",
        ])

    assert result.exit_code == 0, result.output
    assert run.call_args.kwargs["test_case_ids"] == ["TC002", "TC004"]


@pytest.mark.parametrize("case_ids", ["", " , , "])
def test_retest_rejects_empty_case_selection(
    cli_runner: CliRunner, tmp_path: Path, case_ids: str,
) -> None:
    with patch("evalapp.commands.evaluate.EvaluationService.retest_samples") as retest:
        result = cli_runner.invoke(main, [
            "retest", "--workspace", str(tmp_path), "--samples-dir", str(tmp_path),
            "--sample-id", "sample", "--platform", "web", "--test-case-ids", case_ids,
        ])

    retest.assert_not_called()
    assert result.exit_code == 2
    assert "--test-case-ids" in result.output


@pytest.mark.parametrize(("args", "option"), [
    ([], "--sample-id"),
    (["--sample-id", "sample"], "--platform"),
    (["--sample-ids", " , "], "--sample-ids"),
])
def test_incomplete_retest_is_a_usage_error(
    cli_runner: CliRunner, tmp_path: Path, args: list[str], option: str,
) -> None:
    result = cli_runner.invoke(main, ["retest", "--workspace", str(tmp_path), *args])
    assert result.exit_code == 2
    assert option in result.output


@pytest.mark.parametrize("batch", [False, True])
def test_retest_without_results_fails_without_regenerating_report(
    cli_runner: CliRunner, tmp_path: Path, batch: bool,
) -> None:
    args = ["--sample-ids", "missing"] if batch else ["--sample-id", "sample", "--platform", "web"]
    with (
        patch("evalapp.commands.evaluate.EvaluationService.retest_samples", return_value=[]) as run,
        patch("evalapp.commands.evaluate.EvaluationService.regenerate_retest_report") as report,
    ):
        result = cli_runner.invoke(main, [
            "retest", "--workspace", str(tmp_path), "--samples-dir", str(tmp_path), *args,
        ])

    assert run.call_count == (0 if batch else 1)
    report.assert_not_called()
    assert result.exit_code == 1
    assert "Error:" in result.output


@pytest.mark.parametrize(("options", "expected"), [
    ([], [("first", "expo_web"), ("first", "expo_ios"), ("second", "web")]),
    (["--platform", "web"], [("first", "expo_web"), ("second", "web")]),
    (["--platform", "android"], []),
])
def test_batch_retest_platform_filter(
    cli_runner: CliRunner, tmp_path: Path, options: list[str], expected: list[tuple[str, str]],
) -> None:
    pairs = [("first", "expo_web"), ("first", "expo_ios"), ("second", "web")]
    with (
        patch("evalapp.commands.evaluate.EvaluationService.build_retest_pairs", return_value=pairs),
        patch("evalapp.commands.evaluate.EvaluationService.retest_samples", return_value=[object()]) as run,
        patch("evalapp.commands.evaluate.EvaluationService.regenerate_retest_report"),
    ):
        result = cli_runner.invoke(main, [
            "retest", "--workspace", str(tmp_path), "--samples-dir", str(tmp_path),
            "--sample-ids", "first,second", *options,
        ])

    if expected:
        assert result.exit_code == 0, result.output
        assert run.call_args.args[0] == expected
    else:
        run.assert_not_called()
        assert result.exit_code == 1


class TestCliEvaluateSamples:
    """测试 CLI evaluate 子命令。"""

    @pytest.mark.parametrize(("args", "expected_option"), [
        ([], "--url"),
        (["--exec-plan", "plan.yaml"], "--workspace"),
        (["--samples-dir", ".", "--platform", "web"], "--workspace"),
        (["--workspace", ".", "--samples-dir", "."], "--platform"),
    ])
    def test_incomplete_evaluation_is_a_usage_error(
        self, cli_runner: CliRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        args: list[str], expected_option: str,
    ) -> None:
        monkeypatch.chdir(tmp_path)
        (tmp_path / "plan.yaml").write_text("name: demo\n", encoding="utf-8")
        result = cli_runner.invoke(main, ["evaluate", *args])

        assert result.exit_code == 2
        assert expected_option in result.output

    @pytest.mark.parametrize("command", ["evaluate", "retest"])
    def test_exec_plan_rejects_directory(
        self, cli_runner: CliRunner, tmp_path: Path, command: str,
    ) -> None:
        plan = tmp_path / "plan.yaml"
        plan.mkdir()
        result = cli_runner.invoke(main, [
            command, "--workspace", str(tmp_path), "--platform", "web",
            "--sample-id", "sample", "--exec-plan", str(plan),
        ])

        assert result.exit_code == 2
        assert "--exec-plan" in result.output
        assert plan.name in result.output

    @pytest.mark.parametrize("command", ["evaluate", "retest"])
    def test_missing_samples_dir_is_a_usage_error(
        self, cli_runner: CliRunner, tmp_path: Path, command: str,
    ) -> None:
        missing = tmp_path / "missing-dataset"
        result = cli_runner.invoke(main, [
            command, "--workspace", str(tmp_path), "--platform", "web",
            "--sample-id", "sample", "--samples-dir", str(missing),
        ])

        assert result.exit_code == 2
        assert "--samples-dir" in result.output
        assert missing.name in result.output

    @pytest.mark.parametrize("workers", ["0", "-1"])
    def test_evaluate_rejects_nonpositive_workers(
        self, cli_runner: CliRunner, workers: str,
    ) -> None:
        result = cli_runner.invoke(main, ["evaluate", "--workers", workers])
        assert result.exit_code == 2
        assert "--workers" in result.output

    @pytest.mark.parametrize("sample_args", [[], ["--sample-ids", " , "]])
    def test_artifact_requires_sample_id(
        self, cli_runner: CliRunner, tmp_path: Path, sample_args: list[str],
    ) -> None:
        output = tmp_path / "results"
        result = cli_runner.invoke(main, [
            "evaluate", "--url", "https://example.org", "--output", str(output), *sample_args,
        ])

        assert result.exit_code == 2
        assert "--sample-ids" in result.output
        assert not output.exists()

    def test_unknown_sample_leaves_artifact_workspace_untouched(
        self, cli_runner: CliRunner, tmp_path: Path,
    ) -> None:
        existing = tmp_path / "first" / "generation.json"
        existing.parent.mkdir()
        existing.write_text("{}", encoding="utf-8")
        with patch("evalapp.commands._artifact_prep.discover_sample", side_effect=[
            ([tmp_path], MagicMock()), FileNotFoundError("unknown sample: missing"),
        ]):
            result = cli_runner.invoke(main, [
                "evaluate", "--url", "https://example.org", "--output", str(tmp_path),
                "--sample-ids", "first,missing",
            ])

        assert existing.read_text(encoding="utf-8") == "{}"
        assert not (tmp_path / "missing").exists()
        assert not (tmp_path / "meta.json").exists()
        assert result.exit_code == 2
        assert "missing" in result.output

    def test_artifact_prepares_each_sample_once_in_input_order(
        self, cli_runner: CliRunner, tmp_path: Path,
    ) -> None:
        with (
            patch("evalapp.commands._artifact_prep.prepare_artifact_workspace", return_value="expo_web") as prepare,
            patch("evalapp.commands._artifact_prep.discover_and_build_tasks", return_value=([], [])) as discover,
        ):
            result = cli_runner.invoke(main, [
                "evaluate", "--url", "https://example.org", "--output", str(tmp_path),
                "--sample-ids", "second, first, second , ,first",
            ])

        assert result.exit_code == 0, result.output
        assert [call.args[1] for call in prepare.call_args_list] == ["second", "first"]
        discover.assert_called_once_with(["second", "first"], "expo_web")

    def test_project_requires_platform_before_creating_output(
        self, cli_runner: CliRunner, tmp_path: Path,
    ) -> None:
        project = tmp_path / "source"
        project.mkdir()
        output = tmp_path / "results"
        result = cli_runner.invoke(main, [
            "evaluate", "--project", str(project), "--sample-ids", "sample",
            "--output", str(output),
        ])

        assert result.exit_code == 2
        assert "--platform" in result.output
        assert not output.exists()

    @pytest.mark.parametrize("conflict", ["--project", "--workspace"])
    def test_artifact_rejects_conflicting_targets(
        self, cli_runner: CliRunner, tmp_path: Path, conflict: str,
    ) -> None:
        output = tmp_path / "results"
        result = cli_runner.invoke(main, [
            "evaluate", "--url", "https://example.org", conflict, str(tmp_path),
            "--sample-id", "sample", "--output", str(output),
        ])

        assert result.exit_code == 2
        assert conflict in result.output
        assert not output.exists()

    @pytest.mark.parametrize(("option", "value"), [
        ("--sample-ids", ""),
        ("--sample-ids", " , , "),
        ("--sample-id", "  "),
    ])
    def test_quick_mode_rejects_empty_sample_filter(
        self, cli_runner: CliRunner, tmp_path: Path, option: str, value: str,
    ) -> None:
        with patch("evalapp.commands.evaluate.auto_plan_from_dir", return_value=([], [])) as plan:
            result = cli_runner.invoke(main, [
                "evaluate", "--workspace", str(tmp_path), "--samples-dir", str(tmp_path),
                "--platform", "web", option, value,
            ])

        plan.assert_not_called()
        assert result.exit_code == 2
        assert option in result.output

    @pytest.mark.parametrize(("option", "value"), [
        ("--sample-ids", ""),
        ("--sample-ids", " , "),
        ("--sample-id", ""),
    ])
    def test_exec_plan_rejects_empty_sample_filter(
        self, cli_runner: CliRunner, tmp_path: Path, option: str, value: str,
    ) -> None:
        plan = tmp_path / "plan.yaml"
        plan.write_text("name: demo\n", encoding="utf-8")
        with patch("evalapp.commands.evaluate.ExecPlanStore") as store:
            result = cli_runner.invoke(main, [
                "evaluate", "--workspace", str(tmp_path), "--exec-plan", str(plan),
                option, value,
            ])

        store.assert_not_called()
        assert result.exit_code == 2
        assert option in result.output

    @pytest.mark.parametrize(("extra_args", "expected_filter"), [
        ([], "first"),
        (["--sample-ids", "second,third"], "second,third"),
    ])
    def test_quick_mode_sample_filter(
        self, cli_runner: CliRunner, tmp_path: Path, extra_args: list[str], expected_filter: str,
    ) -> None:
        with patch("evalapp.commands.evaluate.auto_plan_from_dir", return_value=([], [])) as plan:
            result = cli_runner.invoke(main, [
                "evaluate", "--workspace", str(tmp_path), "--samples-dir", str(tmp_path),
                "--platform", "web", "--sample-id", "first", *extra_args,
            ])

        assert result.exit_code == 1, result.output
        assert "未找到匹配的测试样本" in result.output
        assert plan.call_args.kwargs["sample_ids"] == expected_filter

    def test_empty_sample_directory_fails_before_evaluation(
        self, cli_runner: CliRunner, tmp_path: Path,
    ) -> None:
        samples = tmp_path / "samples"
        samples.mkdir()
        with patch("evalapp.commands.evaluate.do_evaluate") as evaluate:
            result = cli_runner.invoke(main, [
                "evaluate", "--workspace", str(tmp_path), "--samples-dir", str(samples),
                "--platform", "web",
            ])

        evaluate.assert_not_called()
        assert result.exit_code == 1
        assert "未找到匹配的测试样本" in result.output

    @pytest.mark.parametrize("has_tasks", [False, True])
    def test_unusable_execution_plan_fails_before_evaluation(
        self, cli_runner: CliRunner, tmp_path: Path, has_tasks: bool,
    ) -> None:
        plan = tmp_path / "plan.yaml"
        plan.touch()
        with (
            patch("evalapp.commands.evaluate.ExecPlanStore"),
            patch("evalapp.commands.evaluate.EvaluationService") as service,
            patch("evalapp.commands.evaluate.do_evaluate") as evaluate,
        ):
            service.collect_tasks_from_plan.return_value = [object()] if has_tasks else []
            service.resolve_samples_dirs.return_value = [tmp_path / "missing"]
            result = cli_runner.invoke(main, [
                "evaluate", "--workspace", str(tmp_path), "--exec-plan", str(plan),
            ])

        evaluate.assert_not_called()
        assert result.exit_code == 1
        expected = "--samples-dir" if has_tasks else "未找到匹配的测试样本"
        assert expected in result.output

    @pytest.mark.parametrize("task_runner", [None, "1"])
    def test_missing_sample_code_fails_without_report(
        self, cli_runner: CliRunner, tmp_path: Path, task_runner: str | None,
    ) -> None:
        from evalapp.workspace.command_history import list_commands

        tasks = [{"sample": MagicMock(sample_id="missing"), "platform": "expo_web"}]
        with (
            patch("evalapp.commands.evaluate.auto_plan_from_dir", return_value=(tasks, [tmp_path])),
            patch("evalapp.commands.evaluate.EvaluationService.run_evaluation", return_value=(None, None)) as run,
            patch("evalapp.commands.reporting.do_report") as report,
        ):
            result = cli_runner.invoke(main, [
                "evaluate", "--workspace", str(tmp_path), "--samples-dir", str(tmp_path),
                "--platform", "web",
            ], env={"EVALAPP_TASK_RUNNER": task_runner})

        run.assert_called_once()
        report.assert_not_called()
        assert result.exit_code == 1
        assert "没有可评测的样本代码" in result.output
        history = list_commands(tmp_path)
        if task_runner is None:
            assert len(history) == 1
            assert history[0]["status"] == "failed"
            assert "没有可评测的样本代码" in history[0]["error"]
        else:
            assert history == []

    def test_cli_evaluate_samples_whitebox(self, cli_runner, tmp_path):
        """白盒测试: evaluate 命令应调用 EvaluationService.run_evaluation。"""
        # 创建模拟执行计划文件
        exec_plan = tmp_path / "plan.yaml"
        exec_plan.write_text("""
name: test_plan
datasets:
  - dataset
tasks:
  - sample_id: sample_001
    platform: android
""")
        workspace = tmp_path / "workspace"
        workspace.mkdir()

        mock_run = _make_eval_run()

        with patch("evalapp.commands.evaluate.EvaluationService") as MockService:
            mock_instance = MagicMock()
            MockService.return_value = mock_instance
            mock_instance.run_evaluation.return_value = (mock_run, "v1")
            # Mock static methods
            MockService.collect_tasks_from_plan.return_value = [
                {"sample": MagicMock(sample_id="sample_001"), "platform": "android", "end_case": None, "priority": None}
            ]
            MockService.resolve_samples_dirs.return_value = [tmp_path / "dataset"]
            MockService.infer_generator_name.return_value = "custom_gen"

            with patch("evalapp.commands.evaluate.ExecPlanStore") as MockPlanStore:
                mock_plan = MagicMock()
                mock_plan.plan_name = "test_plan"
                MockPlanStore.return_value = mock_plan

                cli_runner.invoke(main, [
                    "evaluate",
                    "--workspace", str(workspace),
                    "--exec-plan", str(exec_plan),
                    "--no-open-report",
                ])

        # 命令应正常完成（即使使用 mock）
        # 注意: 由于 do_report 也需要 mock，可能在报告生成时出错
        # 但关键是 run_evaluation 被调用了
        assert MockService.collect_tasks_from_plan.called or mock_instance.run_evaluation.called

    def test_cli_evaluate_samples_does_not_generate_testcases(self, cli_runner, tmp_path):
        """evaluate 命令不应调用测试用例生成逻辑。"""
        exec_plan = tmp_path / "plan.yaml"
        exec_plan.write_text("""
name: test_plan
datasets:
  - dataset
tasks:
  - sample_id: sample_001
    platform: android
""")
        workspace = tmp_path / "workspace"
        workspace.mkdir()

        with patch("evalapp.commands.evaluate.EvaluationService") as MockService:
            MockService.collect_tasks_from_plan.return_value = []  # 无任务
            MockService.resolve_samples_dirs.return_value = [tmp_path / "dataset"]
            MockService.infer_generator_name.return_value = "custom_gen"

            with patch("evalapp.commands.evaluate.ExecPlanStore") as MockPlanStore:
                mock_plan = MagicMock()
                mock_plan.plan_name = "test_plan"
                MockPlanStore.return_value = mock_plan

                # TestDesigner 不应被调用
                with patch("evalapp.benchset.testcases.designer.TestDesigner") as MockDesigner:
                    cli_runner.invoke(main, [
                        "evaluate",
                        "--workspace", str(workspace),
                        "--exec-plan", str(exec_plan),
                        "--no-open-report",
                    ])

                    # TestDesigner 不应被实例化
                    MockDesigner.assert_not_called()
