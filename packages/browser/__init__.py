"""
CareerAgent Browser Automation Package (AWS Bedrock AgentCore Browser + Playwright / CDP)
"""

from .agent import BrowserAgent
from .form_interpreter import FormInterpreter
from .state_machine import BrowserStateMachine

__all__ = [
    "BrowserAgent",
    "FormInterpreter",
    "BrowserStateMachine",
]
