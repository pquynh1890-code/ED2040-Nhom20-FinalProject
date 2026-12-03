from __future__ import annotations

import re
import uuid
from typing import Any

import quiz_service


_QUESTION_HEADER = re.compile(r"^\s*CÂU\s+(\d+)\s*:\s*(.*?)\s*$", re.IGNORECASE)
_OPTION = re.compile(r"^\s*([A-H])\s*[.)|]\s*(.+?)\s*$", re.IGNORECASE)
_FIELD = re.compile(r"^\s*([^:]+)\s*:\s*(.*?)\s*$")


def _question_type(value: str | None, choices: list[str], answer: str) -> str:
    if value:
        normalized = value.casefold().strip()
        if normalized in {"single", "một đáp án", "trắc nghiệm một đáp án"}:
            return "single"
        if normalized in {"multiple", "nhiều đáp án", "trắc nghiệm nhiều đáp án"}:
            return "multiple"
        if normalized in {"true_false", "đúng/sai", "đúng sai"}:
            return "true_false"
        if normalized in {"matching", "nối cặp", "nối"}:
            return "matching"
        raise ValueError(f"Loại câu hỏi không hợp lệ: {value}.")
    if choices and {
        choice.casefold().strip() for choice in choices
    } in ({"đúng", "sai"}, {"true", "false"}):
        return "true_false"
    if "|" in answer:
        return "matching"
    if len([item for item in answer.split(",") if item.strip()]) > 1:
        return "multiple"
    return "single"


def _difficulty(value: str | None) -> str:
    if value is None or not value.strip():
        return "medium"
    normalized = value.casefold().strip()
    aliases = {
        "easy": "easy",
        "dễ": "easy",
        "medium": "medium",
        "trung bình": "medium",
        "hard": "hard",
        "khó": "hard",
    }
    if normalized not in aliases:
        raise ValueError(f"Độ khó không hợp lệ: {value}. Dùng Dễ, Trung bình hoặc Khó.")
    return aliases[normalized]


def parse_bulk_questions(text: str) -> list[dict[str, Any]]:
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Hãy dán danh sách câu hỏi trước khi phân tích.")

    lines = text.splitlines()
    headers = [
        (index, match)
        for index, line in enumerate(lines)
        if (match := _QUESTION_HEADER.match(line))
    ]
    if not headers:
        raise ValueError('Không tìm thấy câu hỏi. Mỗi câu phải bắt đầu bằng "CÂU [số]:".')
    if len(headers) > 100:
        raise ValueError(
            "Danh sách vượt quá 100 câu hỏi. Hãy chia thành nhiều lần nhập."
        )

    blocks: list[dict[str, Any]] = []
    seen_numbers: dict[int, list[int]] = {}
    for index, (line_number, header) in enumerate(headers):
        number = int(header.group(1))
        question: dict[str, Any] = {
            "item_id": uuid.uuid4().hex,
            "question_number": number,
            "prompt": header.group(2).strip(),
            "question_type": "single",
            "choices_text": "",
            "correct_text": "",
            "explanation": "",
            "points": 10,
            "difficulty": "medium",
            "errors": [],
            "syntax_errors": [],
        }
        seen_numbers.setdefault(number, []).append(index)
        choice_lines: list[str] = []
        pair_lines: list[str] = []
        choices: dict[str, str] = {}
        declared_type: str | None = None
        answer: str | None = None
        difficulty: str | None = None
        matching_section = False
        explanation_continues = False
        end_line = headers[index + 1][0] if index + 1 < len(headers) else len(lines)

        for raw_line in lines[line_number + 1 : end_line]:
            line = raw_line.strip()
            if not line:
                continue
            field = _FIELD.match(line)
            if field:
                key = field.group(1).casefold().strip()
                value = field.group(2).strip()
                if key in {"loại", "loại câu hỏi"}:
                    declared_type = value
                    matching_section = value.casefold() in {"matching", "nối cặp", "nối"}
                    explanation_continues = False
                    continue
                if key in {"đáp án", "đáp án đúng"}:
                    answer = value
                    explanation_continues = False
                    continue
                if key in {"giải thích", "lời giải thích"}:
                    question["explanation"] = value
                    explanation_continues = bool(value)
                    continue
                if key in {"điểm"}:
                    try:
                        question["points"] = int(value)
                    except ValueError:
                        question["points"] = value
                    explanation_continues = False
                    continue
                if key in {"độ khó"}:
                    difficulty = value
                    explanation_continues = False
                    continue
                if key in {"nối cặp", "các cặp"}:
                    matching_section = True
                    explanation_continues = False
                    continue

            option = _OPTION.match(line)
            if option:
                option_key = option.group(1).upper()
                choices[option_key] = option.group(2).strip()
                choice_lines.append(f"{option_key} | {option.group(2).strip()}")
                explanation_continues = False
                continue

            if matching_section:
                pair = line.removeprefix("-").strip()
                if "|" not in pair:
                    question["syntax_errors"].append(
                        f"Dòng nối cặp không đúng cú pháp: {line}"
                    )
                else:
                    left, right = (part.strip() for part in pair.split("|", 1))
                    pair_lines.append(f"{left} | {right}")
                explanation_continues = False
                continue

            if explanation_continues:
                question["explanation"] = (
                    f"{question['explanation']}\n{line}".strip()
                )
                continue
            if not choices and not choice_lines:
                question["prompt"] = f"{question['prompt']}\n{line}".strip()
            else:
                question["syntax_errors"].append(
                    f"Dòng không nhận diện được: {line}"
                )

        try:
            question["question_type"] = _question_type(
                declared_type, list(choices.values()), answer or ""
            )
        except ValueError:
            question["question_type"] = declared_type or "single"
        try:
            question["difficulty"] = _difficulty(difficulty)
        except ValueError:
            question["difficulty"] = difficulty or "medium"

        if question["question_type"] == "matching":
            question["choices_text"] = "\n".join(pair_lines)
            question["correct_text"] = ""
        else:
            question["choices_text"] = "\n".join(choice_lines)
            question["correct_text"] = answer or ""
            if question["question_type"] == "true_false" and answer:
                answer_key = answer.casefold().strip()
                if answer_key in {"đúng", "true"}:
                    question["correct_text"] = "true"
                elif answer_key in {"sai", "false"}:
                    question["correct_text"] = "false"
                elif answer_key in {key.casefold() for key in choices}:
                    matching_key = next(
                        key for key in choices if key.casefold() == answer_key
                    )
                    answer_key = choices[matching_key].casefold().strip()
                    if answer_key in {"đúng", "true"}:
                        question["correct_text"] = "true"
                    elif answer_key in {"sai", "false"}:
                        question["correct_text"] = "false"
                    else:
                        question["syntax_errors"].append(
                            "Đáp án Đúng/Sai phải là Đúng, Sai hoặc mã phương án tương ứng."
                        )
                else:
                    question["syntax_errors"].append(
                        "Đáp án Đúng/Sai phải là Đúng, Sai hoặc mã phương án tương ứng."
                    )

        question["errors"] = validate_import_question(question)
        if number <= 0:
            question["errors"].append("Số câu phải lớn hơn 0.")
        blocks.append(question)

    for number, indexes in seen_numbers.items():
        if len(indexes) > 1:
            for block_index in indexes:
                blocks[block_index]["errors"].append(
                    f"Số câu {number} bị trùng trong danh sách."
                )
    return blocks


def validate_import_question(question: dict[str, Any]) -> list[str]:
    errors = list(question.get("syntax_errors", []))
    try:
        question["question_type"] = _question_type(
            question.get("question_type"),
            [],
            question.get("correct_text", ""),
        )
        question["difficulty"] = _difficulty(question.get("difficulty"))
        points = question.get("points")
        if isinstance(points, str) and points.strip().isdigit():
            points = int(points.strip())
            question["points"] = points
        quiz_service.validate_question_data(
            question.get("prompt"),
            question.get("question_type"),
            question.get("choices_text", ""),
            question.get("correct_text", ""),
            question.get("explanation", ""),
            points,
            question.get("difficulty", "medium"),
        )
    except (TypeError, ValueError) as error:
        errors.append(str(error))
    return list(dict.fromkeys(errors))
