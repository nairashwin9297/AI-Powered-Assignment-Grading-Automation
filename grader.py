"""
grader.py — Claude API grading logic for the grading pipeline.

Constructs prompts from rubric + parsed notebook, calls Claude,
and returns structured grading results.
"""

import json
import anthropic
from typing import Optional


def build_prompt(rubric: str, questions: list[dict], notebook_text: str) -> str:
    """
    Build the grading prompt for Claude.

    Args:
        rubric: The assignment rubric/requirements text.
        questions: List of dicts with "description" and "points" keys.
        notebook_text: Formatted notebook content from parser.format_for_claude().

    Returns:
        The full prompt string.
    """
    questions_block = "\n".join(
        f"Q{i+1} ({q['points']} pts): {q['description']}"
        for i, q in enumerate(questions)
    )

    total_points = sum(q["points"] for q in questions)

    return f"""You are an experienced teaching assistant grading a student's Jupyter notebook assignment.
Your job is to evaluate each question/task carefully and provide constructive, student-facing feedback.

## Assignment Rubric & Requirements
{rubric}

## Questions/Tasks and Point Values
{questions_block}

Total possible points: {total_points}

## Student Submission
{notebook_text}

## Grading Instructions
1. Evaluate each question/task based on the rubric.
2. Be fair but thorough — check for correctness, completeness, and code quality.
3. If code has errors in the output, note that the code did not run successfully.
4. If a question was not attempted, give 0 points and note it.
5. Write feedback in a constructive, student-facing tone (as if you're talking to them).

## Required Output Format
Respond ONLY with valid JSON, no markdown fences, no preamble. Use this exact structure:

{{
  "questions": [
    {{
      "question": 1,
      "score": <number>,
      "max": <max points for this question>,
      "feedback": "<2-3 sentences, constructive, specific>",
      "issues": ["<specific issue 1>", "<specific issue 2>"]
    }}
  ],
  "canvas_comment": "<A single block of text formatted as:\\nQ1: score/max — feedback\\nQ2: score/max — feedback\\n...\\nTotal: X/{total_points}>",
  "total_score": <number>,
  "max_score": {total_points},
  "overall_notes": "<1-2 sentences of overall impression, optional>"
}}"""


def grade_notebook(
    rubric: str,
    questions: list[dict],
    notebook_text: str,
    api_key: str,
    model: str = "claude-sonnet-4-20250514",
) -> dict:
    """
    Send a student notebook to Claude for grading.

    Args:
        rubric: Assignment rubric text.
        questions: List of question dicts.
        notebook_text: Formatted notebook string.
        api_key: Anthropic API key.
        model: Model to use (default: claude-sonnet-4-20250514).

    Returns:
        Parsed grading result dict, or a dict with an "error" key on failure.
    """
    prompt = build_prompt(rubric, questions, notebook_text)
    total_points = sum(q["points"] for q in questions)

    try:
        client = anthropic.Anthropic(api_key=api_key)
        message = client.messages.create(
            model=model,
            max_tokens=2000,
            messages=[{"role": "user", "content": prompt}],
        )

        # Extract text from response
        text = ""
        for block in message.content:
            if block.type == "text":
                text += block.text

        # Clean and parse JSON
        text = text.strip()
        # Remove markdown fences if Claude added them anyway
        if text.startswith("```"):
            text = text.split("\n", 1)[1] if "\n" in text else text[3:]
        if text.endswith("```"):
            text = text[:-3]
        text = text.strip()

        result = json.loads(text)
        return result

    except json.JSONDecodeError as e:
        return _error_result(
            f"Failed to parse Claude's response as JSON: {e}",
            questions, total_points
        )
    except anthropic.APIError as e:
        return _error_result(
            f"Claude API error: {e}",
            questions, total_points
        )
    except Exception as e:
        return _error_result(
            f"Unexpected error: {e}",
            questions, total_points
        )


def _error_result(error_msg: str, questions: list[dict], total_points: int) -> dict:
    """Build a fallback result when grading fails."""
    return {
        "error": error_msg,
        "questions": [
            {
                "question": i + 1,
                "score": 0,
                "max": q["points"],
                "feedback": "Automated grading failed — please review manually.",
                "issues": [],
            }
            for i, q in enumerate(questions)
        ],
        "canvas_comment": f"[Automated grading encountered an error: {error_msg}]\nPlease grade manually.",
        "total_score": 0,
        "max_score": total_points,
        "overall_notes": error_msg,
    }
