"""Designation parsing: seniority level, business function, decision-maker flag."""
from __future__ import annotations

import re
from dataclasses import dataclass

from . import config
from .normalize import clean_text

_JUNIOR_MODIFIERS = re.compile(r"\b(assistant|associate|junior|deputy|intern|trainee|executive assistant)\b", re.I)

# Order matters: first match wins.
_SENIORITY_RULES: list[tuple[str, re.Pattern]] = [
    ("VP", re.compile(r"\b(vice[\s-]?president|svp|evp|avp|vp)\b", re.I)),
    ("C-Level", re.compile(
        r"\b(chief|c[a-z]o|ceo|cfo|coo|cto|cio|cmo|ciso|cpo|chro|founder|co-?founder|owner|"
        r"president|managing director|managing partner|general manager|chairman)\b", re.I)),
    ("Head", re.compile(r"\bhead\b", re.I)),
    ("Director", re.compile(r"\bdirector\b", re.I)),
    ("Manager", re.compile(r"\b(manager|lead|supervisor|principal|team lead)\b", re.I)),
]

_FUNCTION_RULES: list[tuple[str, re.Pattern]] = [
    ("Cybersecurity", re.compile(r"\b(security|ciso|infosec|cyber|risk and compliance)\b", re.I)),
    ("Data & AI", re.compile(r"\b(data|analytics|artificial intelligence|machine learning|\bai\b|ml|bi\b|insight)\b", re.I)),
    ("IT & Technology", re.compile(r"\b(it|information technology|technology|cio|cto|infrastructure|digital|cloud|devops|software)\b", re.I)),
    ("Engineering", re.compile(r"\b(engineering|engineer|r&d|research and development|development)\b", re.I)),
    ("Marketing", re.compile(r"\b(marketing|cmo|brand|demand gen|growth|communications|content|campaign)\b", re.I)),
    ("Sales", re.compile(r"\b(sales|revenue|business development|cro|account|partnerships|alliances)\b", re.I)),
    ("Customer Success", re.compile(r"\b(customer success|customer experience|support|service)\b", re.I)),
    ("Finance", re.compile(r"\b(finance|financial|cfo|treasury|accounting|controller|audit)\b", re.I)),
    ("Human Resources", re.compile(r"\b(hr|human resources|people|talent|chro|learning)\b", re.I)),
    ("Operations", re.compile(r"\b(operations|coo|process|quality|plant|production)\b", re.I)),
    ("Supply Chain & Procurement", re.compile(r"\b(supply chain|procurement|sourcing|logistics|purchasing|vendor)\b", re.I)),
    ("Product", re.compile(r"\b(product|cpo|ux|design)\b", re.I)),
    ("Legal & Compliance", re.compile(r"\b(legal|counsel|compliance|general counsel|privacy)\b", re.I)),
]

_EXEC_FUNCTION = {"ceo": "General Management", "founder": "General Management", "president": "General Management",
                  "managing director": "General Management", "owner": "General Management"}


@dataclass(frozen=True)
class Designation:
    title: str
    seniority: str
    function: str
    is_decision_maker: bool


def classify(title: str) -> Designation:
    t = clean_text(title)
    if not t:
        return Designation("", "Unknown", "Unknown", False)

    seniority = "Individual Contributor"
    for level, rx in _SENIORITY_RULES:
        if rx.search(t):
            seniority = level
            break
    # "Assistant Director", "Associate VP", "Deputy Head" are not budget owners
    if seniority in {"Director", "Head", "VP"} and re.search(r"\b(assistant|junior|intern|trainee)\b", t, re.I):
        seniority = "Manager"
    elif seniority == "C-Level" and re.search(r"\b(assistant|executive assistant|to the)\b", t, re.I):
        seniority = "Individual Contributor"

    function = "Other"
    for fn, rx in _FUNCTION_RULES:
        if rx.search(t):
            function = fn
            break
    else:
        low = t.lower()
        for kw, fn in _EXEC_FUNCTION.items():
            if kw in low:
                function = fn
                break
    return Designation(t, seniority, function, seniority in config.DECISION_MAKER_LEVELS)
