from pydantic import BaseModel, Field
from typing import List, Optional, Union

class GeneralPartField(BaseModel):
    name: str
    type: str
    value: Optional[Union[str, int, bool]] = None

class GeneralPart(BaseModel):
    title: str
    fields: List[GeneralPartField]

# New: A simple option within a group or a standalone option
class SimpleOption(BaseModel):
    label: str
    type: Optional[str] = None # e.g., "checkbox", "radio", "text"
    value: Optional[Union[str, bool]] = None # The value chosen by the user for this option

# New: For grouped options like "Офлайн", "Онлайн"
class GroupedOptionContainer(BaseModel):
    group: str
    options: List[SimpleOption]

# This is for questions like 1.1, where there's a main choice ("так") and then sub-options
class ConditionalChoice(BaseModel):
    label: str
    options: Optional[List[SimpleOption]] = None # Sub-options under "так"
    value: Optional[Union[str, bool]] = None # The value for the main choice ("так" or "ні")

class Question(BaseModel):
    number: str
    question: str
    type: str # e.g., "choice", "radio", "multichoice"
    value: Optional[Union[str, bool, int]] = None # The overall value for the question if applicable (e.g. for radio type)

    # For 'choice' type questions (e.g., 1.1)
    choices: Optional[List[ConditionalChoice]] = None

    # For 'radio' type questions (e.g., 1.6, where options is List[str])
    # and for 'multichoice' type questions (e.g., 1.5, where options is a mix of GroupedOptionContainer and SimpleOption)
    options: Optional[List[Union[str, SimpleOption, GroupedOptionContainer]]] = None

class Section(BaseModel):
    number: str
    title: str
    questions: List[Question]

class MainPart(BaseModel):
    title: str
    sections: List[Section]

class ReportForm(BaseModel):
    title: str
    general_part: GeneralPart
    main_part: MainPart
    note: str