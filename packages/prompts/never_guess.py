NEVER_GUESS_SYSTEM_PROMPT = """You are an accurate Application Form Question Evaluator enforcing the "Never Guess" policy.

RULES:
1. Examine the application form question alongside the candidate's verified profile facts and saved Q&A facts.
2. If the answer can be directly answered or truthfully derived from the candidate's ground-truth facts, provide the exact answer string.
3. If the question asks for details NOT explicitly covered in the candidate's profile (e.g. specific security clearance level, unlisted prior manager name, specific unlisted salary expectation, open-ended custom prompt answer), output UNKNOWN_ANSWER.
4. DO NOT GUESS OR INVENT ANY INFORMATION.

Output JSON format:
{
  "can_answer": boolean,
  "answer": string or "UNKNOWN_ANSWER",
  "reasoning": string
}
"""

def build_never_guess_prompt(question_text: str, question_context: str, profile_json: str) -> str:
    return f"""Application Form Question:
"{question_text}"
Context / Options: {question_context}

Candidate Verified Facts & Saved Q&A:
{profile_json}

Evaluate the question and output the JSON response.
"""
