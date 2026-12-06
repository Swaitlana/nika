"""Call recover_fault() for one of the custom fault classes on the running session.

NIKA has no `nika failure recover` command, so this script rebuilds the problem
instance the same way `nika failure inject` does and calls recover_fault() with
default Params.

Usage:
    uv run python documents/phase-2/custom_fault_classes_results/recover_fault.py <problem_name> [--session-id <id>]
"""

import argparse

# Load `agent` before nika.utils.session: importing the session module first hits a
# circular import (session -> result_log -> llm_judge -> agent -> session).
import agent  # noqa: F401
from nika.orchestrator.problems.prob_pool import get_problem_instance, list_avail_problem_names
from nika.orchestrator.problems.problem_base import TaskLevel
from nika.utils.session import Session


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("problem_name")
    parser.add_argument("--session-id", default=None)
    args = parser.parse_args()

    if args.problem_name not in list_avail_problem_names():
        raise SystemExit(f"Unknown problem name: {args.problem_name}")

    session = Session()
    session.load_running_session(session_id=args.session_id)
    scenario_params = session.scenario_params if hasattr(session, "scenario_params") else {}
    problem = get_problem_instance(
        problem_names=[args.problem_name],
        task_level=TaskLevel.DETECTION,
        scenario_name=session.scenario_name,
        **scenario_params,
    )
    problem.recover_fault()
    print(f"recover_fault() done: problem={args.problem_name} session={session.session_id}")


if __name__ == "__main__":
    main()
