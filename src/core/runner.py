def run_inference(questions, *, retrieve, answer, top_k):
    predictions = []
    for question in questions:
        if question["attachments"]:
            predictions.append({
                "id": question["id"],
                "choice": None,
                "status": "ERROR",
                "error_code": "UNSUPPORTED_ATTACHMENT",
                "diagnostics": {},
            })
            continue

        options = question.get("options")
        if not isinstance(options, dict) or options.keys() != {"A", "B", "C", "D"}:
            predictions.append({
                "id": question["id"],
                "choice": None,
                "status": "ERROR",
                "error_code": "INVALID_QUESTION",
                "diagnostics": {},
            })
            continue

        evidence = retrieve(question, top_k)
        if evidence == []:
            predictions.append({
                "id": question["id"],
                "choice": None,
                "status": "ERROR",
                "error_code": "NO_EVIDENCE",
                "diagnostics": {},
            })
            continue

        try:
            result = answer(question, evidence)
        except RuntimeError:
            predictions.append({
                "id": question["id"],
                "choice": None,
                "status": "ERROR",
                "error_code": "INFERENCE_ERROR",
                "diagnostics": {},
            })
            continue

        choice, diagnostics = result
        if choice not in ("A", "B", "C", "D"):
            predictions.append({
                "id": question["id"],
                "choice": None,
                "status": "ERROR",
                "error_code": "INVALID_CHOICE",
                "diagnostics": diagnostics,
            })
            continue

        predictions.append({
            "id": question["id"],
            "choice": choice,
            "status": "OK",
            "diagnostics": diagnostics,
        })
    return predictions

def run_inference_v2(questions, *, retrieve, answer, top_k):
    # Preflight validation
    for question in questions:
        if not isinstance(question, dict):
            raise ValueError("Question must be a dictionary")

        question_id = question.get("id")
        if not isinstance(question_id, str) or not question_id.strip():
            raise ValueError("Question id must be a non-empty string")

    # Inference pipeline
    predictions = []

    for question in questions:
        if (
            question.get("question_type") not in (
                "single_choice",
                "multiple_choice",
                "true_false",
            )
            or not isinstance(question.get("stem"), str)
            or not question["stem"].strip()
            or not isinstance(question.get("attachments"), list)
            or not isinstance(question.get("options"), dict)
            or not question["options"]
            or any(
                not isinstance(key, str) or not isinstance(value, str)
                for key, value in question["options"].items()
            )
        ):
            predictions.append({
                "id": question["id"],
                "choices": [],
                "status": "ERROR",
                "error_code": "INVALID_QUESTION",
                "diagnostics": {},
            })
            continue

        if question.get("attachments"):
            predictions.append({
                "id": question["id"],
                "choices": [],
                "status": "ERROR",
                "error_code": "UNSUPPORTED_ATTACHMENT",
                "diagnostics": {},
            })
            continue

        try:
            evidence = retrieve(question, top_k)
        except RuntimeError:
            predictions.append({
                "id": question["id"],
                "choices": [],
                "status": "ERROR",
                "error_code": "RETRIEVAL_ERROR",
                "diagnostics": {},
            })
            continue

        if (
            not isinstance(evidence, list)
            or any(
                not isinstance(item, dict)
                for item in evidence
            )
        ):
            predictions.append({
                "id": question["id"],
                "choices": [],
                "status": "ERROR",
                "error_code": "RETRIEVAL_ERROR",
                "diagnostics": {},
            })
            continue

        if evidence == []:
            predictions.append({
                "id": question["id"],
                "choices": [],
                "status": "ERROR",
                "error_code": "NO_EVIDENCE",
                "diagnostics": {},
            })
            continue

        try:
            result = answer(question, evidence)

            if (
                not isinstance(result, tuple)
                or len(result) != 2
                or not isinstance(result[1], dict)
            ):
                raise RuntimeError("Invalid answer output")

            choices, diagnostics = result

        except RuntimeError:
            predictions.append({
                "id": question["id"],
                "choices": [],
                "status": "ERROR",
                "error_code": "INFERENCE_ERROR",
                "diagnostics": {},
            })
            continue

        if (
            not isinstance(choices, list)
            or not choices
            or (
                question["question_type"] in ("single_choice", "true_false")
                and len(choices) != 1
            )
            or any(not isinstance(choice, str) for choice in choices)
            or any(choice not in question["options"] for choice in choices)
            or len(choices) != len(set(choices))
        ):
            predictions.append({
                "id": question["id"],
                "choices": [],
                "status": "ERROR",
                "error_code": "INVALID_CHOICE",
                "diagnostics": diagnostics,
            })
            continue

        selected = set(choices)

        choices = [
            option
            for option in question["options"]
            if option in selected
        ]

        predictions.append({
            "id": question["id"],
            "choices": choices,
            "status": "OK",
            "diagnostics": diagnostics,
        })

    return predictions


def adapt_answer_v1_to_v2(answer_v1):
    """Adapt a legacy single-choice answer callable to v2."""

    def answer_v2(question, evidence):
        if question.get("question_type") != "single_choice":
            raise RuntimeError(
                "Legacy answer adapter only supports single_choice"
            )

        choice, diagnostics = answer_v1(question, evidence)

        return [choice], diagnostics

    return answer_v2
