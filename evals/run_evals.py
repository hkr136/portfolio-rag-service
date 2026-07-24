import json
from pathlib import Path

from app.service import RagService


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    cases = json.loads((root / "evals" / "dataset.json").read_text(encoding="utf-8"))
    service = RagService(root / "knowledge_base")
    results = []
    for case in cases:
        response = service.ask(case["query"])
        cited_sections = [citation.section for citation in response.citations]
        status_passed = case["expected_status"] == response.status
        section_passed = (
            case["expected_section"] in cited_sections
            if case["expected_section"]
            else not cited_sections
        )
        results.append(
            {
                "id": case["id"],
                "expected": case["expected_status"],
                "actual": response.status,
                "expected_section": case["expected_section"],
                "citations": cited_sections,
                "status_passed": status_passed,
                "section_passed": section_passed,
                "passed": status_passed and section_passed,
            }
        )
    passed = sum(row["passed"] for row in results)
    report = {
        "passed": passed,
        "total": len(results),
        "accuracy": round(passed / len(results), 3),
        "results": results,
    }
    artifact_dir = root / "artifacts"
    artifact_dir.mkdir(exist_ok=True)
    report_path = artifact_dir / "eval-report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
