"""
CareerAgent AI Prompts Package
"""
from .stage1_tailor import STAGE_1_TAILOR_SYSTEM_PROMPT, build_stage1_user_prompt
from .stage2_factcheck import STAGE_2_FACTCHECK_SYSTEM_PROMPT, build_stage2_user_prompt
from .never_guess import NEVER_GUESS_SYSTEM_PROMPT, build_never_guess_prompt
from .scoring_prompt import JOB_SCORING_SYSTEM_PROMPT, build_scoring_user_prompt

__all__ = [
    "STAGE_1_TAILOR_SYSTEM_PROMPT",
    "build_stage1_user_prompt",
    "STAGE_2_FACTCHECK_SYSTEM_PROMPT",
    "build_stage2_user_prompt",
    "NEVER_GUESS_SYSTEM_PROMPT",
    "build_never_guess_prompt",
    "JOB_SCORING_SYSTEM_PROMPT",
    "build_scoring_user_prompt",
]

