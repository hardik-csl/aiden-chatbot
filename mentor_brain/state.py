from typing import Annotated, TypedDict
import operator
from langchain_core.messages import BaseMessage

class OnboardingState(TypedDict):
    messages: Annotated[list[BaseMessage], operator.add]
    current_step: str
    employee_name: str
    department_track: str
    sales_phase: int
    sales_module: str
    sales_part: int           # NEW: Tracks which part of the module we are teaching
    learning_journey_id: int
    intent: str               # NEW: Tracks the output of the fast intent router
    roleplay_mode: bool       # NEW: Tracks if we're in active roleplay mode
    scenario: str             # NEW: Dynamic roleplay scenario text
