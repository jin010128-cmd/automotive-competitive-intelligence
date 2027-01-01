"""Boundary-aware matching, shared by planner and retrieval."""
import re
def matches(term, value):
    term=term.strip().casefold();value=str(value).casefold()
    if not term:return False
    if term=='大陆':return bool(re.search(r'大陆(?:集团|汽车|公司)|^大陆$',value))
    if term.isascii():
        return bool(re.search(r'(?<![a-z0-9])'+re.escape(term)+r'(?![a-z0-9])',value))
    return term in value

def groups_for(question,aliases):
    return [{'label':label,'terms':list(dict.fromkeys([*terms,label]))} for label,terms in aliases.items()
            if any(matches(x,question) for x in [label,*terms])]
