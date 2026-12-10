"""Compare step observations in coherent contexts for the study's fixed scaffolds."""

import ast
import math
from dataclasses import dataclass

from backend.content import BLANK_PATTERN, clean_answer
from backend.grading_profiles import MIRROR, PAIR_SUM, PREFIX, WINDOWS, profiles
from backend.runner import run_function

BUILTINS = {"abs", "all", "any", "bool", "enumerate", "float", "int", "len", "list", "max", "min",
            "range", "reversed", "round", "sorted", "sum", "tuple", "zip"}
ASSIGNMENT_NODES = (ast.Assign, ast.AugAssign)
EXPRESSIONS = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.BoolOp, ast.Compare, ast.IfExp, ast.Call, ast.Constant,
               ast.Name, ast.Subscript, ast.Slice, ast.List, ast.Tuple, ast.ListComp, ast.GeneratorExp,
               ast.comprehension, ast.Load, ast.Store, ast.keyword, ast.operator, ast.unaryop, ast.boolop, ast.cmpop)


@dataclass(frozen=True)
class StepAssessment:
    steps: list[bool]
    context: str | None
    review_reasons: tuple[str, ...]


def statement_slots(problem_id):
    return (0, 3) if problem_id in PAIR_SUM or problem_id in MIRROR else ()


def parse_blank(problem_id, index, answer):
    """Return the supported AST, or a status for empty, invalid, unsupported or constraint-violating blanks."""
    if not answer:
        return None, "empty"
    statement = index in statement_slots(problem_id)
    try:
        tree = ast.parse(answer, mode="exec" if statement else "eval")
        if statement:
            if any(not isinstance(node, ASSIGNMENT_NODES) for node in tree.body):
                return None, "unsupported syntax"
            for node in tree.body:
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for target in targets:
                    if not all(name.id in {"left", "right"} for name in ast.walk(target) if isinstance(name, ast.Name)):
                        return None, "unsupported syntax"
                    if any(not isinstance(n, (ast.Name, ast.Tuple, ast.List, ast.Store)) for n in ast.walk(target)):
                        return None, "unsupported syntax"
    except (SyntaxError, ValueError, RecursionError):
        return None, "invalid syntax"
    nodes = list(ast.walk(tree))
    if any(not isinstance(n, (*EXPRESSIONS, ast.Module, *ASSIGNMENT_NODES)) for n in nodes):
        return None, "unsupported syntax"
    for node in nodes:
        if isinstance(node, ast.Name) and node.id.startswith("_") and node.id != "_":
            return None, "unsupported syntax"
        if isinstance(node, ast.Call) and (not isinstance(node.func, ast.Name) or node.func.id not in BUILTINS):
            return None, "unsupported call"
    slicing = any(isinstance(n, ast.Slice) for n in nodes)
    scanning = slicing or any(isinstance(n, (ast.ListComp, ast.GeneratorExp)) for n in nodes)
    calls = [node for node in nodes if isinstance(node, ast.Call)]
    if problem_id == "tutorial" and any(call.func.id in {"max", "sorted"} and len(call.args) == 1 for call in calls):
        return None, "whole-list maximum or sorting"
    if problem_id in MIRROR and index == 2 and (scanning or any(call.func.id in {"reversed", "sorted"} for call in calls)):
        return None, "whole-sequence symmetry check"
    if problem_id in WINDOWS and index == 2 and scanning:
        return None, "window recomputed inside the loop"
    if problem_id in PREFIX and index in (2, 3) and scanning:
        return None, "range recomputed from the input"
    return tree, None


TRACE_SUPPORT = '''
import itertools as _itertools

def _note(index, value):
    if len(_events[index]) >= 2 * _limit:
        raise ValueError("Too many step observations")
    _events[index].append(value[:] if type(value) is list else value)
    return value

def _test(index, value):
    return _note(index, bool(value))

def _maximum_test(value, entry, best):
    _note(2, (bool(value), entry, best))
    return value

def _maximum_update(value, entry):
    _note(3, (value, entry))
    return value

def _indices(index, iterable):
    values = tuple(_itertools.islice(iterable, _limit + 1))
    _note(index, values)
    if len(values) > _limit:
        raise ValueError("Too many loop iterations")
    return values

def _trace(*args):
    global _events, _limit
    _limit = len(args[0]) + 3
    traces = []
    for function in _variants:
        _events = [[], [], [], []]
        try:
            function(*args)
        except (ArithmeticError, IndexError, NameError, TypeError, ValueError):
            pass
        traces.append(_events)
    return traces
'''


def instrument(problem, blanks, name):
    """Each scaffold defines four literal sites, including the two pointer assignments."""
    source = problem.skeleton.replace(f"def {problem.function_name}(", f"def {name}(", 1)
    def wrap(match, line):
        index = int(match.group(1))
        blank = blanks[index]
        if index in statement_slots(problem.id):
            indent = line[:match.start()]
            return f"{blank}\n{indent}_note({index}, (left, right))"
        if problem.id == "tutorial" and index == 2:
            return f"_maximum_test(({blank}), values[i], best)"
        if problem.id == "tutorial" and index == 3:
            return f"_maximum_update(({blank}), values[i])"
        if index == 1 and not statement_slots(problem.id):
            return f"_indices({index}, ({blank}))"
        if index in (1, 2) and statement_slots(problem.id):
            return f"_test({index}, ({blank}))"
        return f"_note({index}, ({blank}))"

    return "\n".join(BLANK_PATTERN.sub(lambda match: wrap(match, line), line) for line in source.splitlines())



def same_step(problem, index, expected, actual, data_size, context):
    if problem.id == "tutorial" and index == 2:
        return len(expected) == len(actual) and all(take == (entry > best) or entry == best
                                                   for take, entry, best in actual)
    if problem.id == "tutorial" and index == 3:
        return (not expected or bool(actual)) and all(equal_numeric(value, entry) for value, entry in actual)
    if index == 0 and problem.id in PREFIX and len(expected) == len(actual) == 1:
        entries = actual[0]
        if not isinstance(entries, list):
            return False
        if context == "inclusive prefix indexed from zero":
            return len(entries) >= data_size and (not entries or entries[-1] == 0)
        return len(entries) >= data_size + 1 and entries[0] == 0
    return equal_numeric(expected, actual)


def equal_numeric(expected, actual):
    if isinstance(expected, list) and isinstance(actual, list):
        return len(expected) == len(actual) and all(equal_numeric(x, y) for x, y in zip(expected, actual))
    if type(expected) is bool or type(actual) is bool:
        return type(expected) is type(actual) and expected == actual
    if expected == actual:
        return True
    if isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
        try:
            return math.isclose(expected, actual, rel_tol=0, abs_tol=1e-9)
        except OverflowError:
            return False
    return False


def assess_steps(problem, answers, tests, whole_program_passed):
    blanks = [clean_answer(answer) for answer in answers]
    parsed = [parse_blank(problem.id, index, answer) for index, answer in enumerate(blanks)]
    statuses = [status for _, status in parsed]
    normalized = [ast.unparse(tree).replace("\n", "; ") if tree is not None else "" for tree, _ in parsed]
    available = [status is None for status in statuses]
    uncertain = {"unsupported syntax", "unsupported call"}
    reasons = {status for status in statuses if status in uncertain}
    if not any(available):
        return StepAssessment([False] * 4, None, tuple(sorted(reasons)))

    variants = {}

    def add_variant(entries):
        key = tuple(entries)
        return variants.setdefault(key, len(variants))

    contexts = []
    for name, reference in profiles(problem):
        complete = [normalized[i] if available[i] else reference[i] for i in range(4)]
        reference_index = add_variant(reference)
        contextual_index = add_variant(complete)
        isolated_indexes = [add_variant([normalized[i] if i == j and available[i] else reference[j] for j in range(4)])
                            for i in range(4)]
        contexts.append((name, reference_index, contextual_index, isolated_indexes))

    names = [f"_variant_{index}" for index in range(len(variants))]
    source = TRACE_SUPPORT + "\n".join(instrument(problem, entries, names[index]) for entries, index in variants.items())
    source += "\n_variants = [" + ", ".join(names) + "]\n"
    result = run_function(source, "_trace", [test.args for test in tests])
    if result.error or len(result.calls) != len(tests) or any(not call.ok for call in result.calls):
        return StepAssessment([False] * 4, None, ("step observations unavailable", *sorted(reasons)))

    def agrees(expected_index, observed_index, step, context_name):
        expected_observed = False
        for test, call in zip(tests, result.calls):
            expected = call.value[expected_index][step]
            observed = call.value[observed_index][step]
            expected_observed |= bool(expected)
            if not same_step(problem, step, expected, observed, len(test.args[0]), context_name):
                return False
        return expected_observed

    candidates = []
    for name, expected, context, isolated in contexts:
        contextual = [available[i] and agrees(expected, context, i, name) for i in range(4)]
        recovered = [contextual[i] or (available[i] and agrees(expected, isolated[i], i, name)) for i in range(4)]
        candidates.append((name, contextual, recovered))
    name, contextual, supported = max(candidates, key=lambda row: (all(row[1]), sum(row[2]), sum(row[1])))
    if whole_program_passed and not all(contextual) and all(available):
        reasons.add("unmodelled solution context")
    if all(supported) and not all(contextual):
        # Four independently compatible blanks are insufficient for a full semantic score.
        supported = contextual
        reasons.add("steps disagree across contexts")
    if all(supported) and not whole_program_passed:
        # With conflicting evidence, hold the output step for adjudication.
        supported[-1] = False
        reasons.add("whole-program result conflicts with step observations")
    if any(supported[i] and not contextual[i] for i in range(4)) and all(bool(blank) for blank in blanks):
        reasons.add("some steps required reference context")
    return StepAssessment(supported, name, tuple(sorted(reasons)))
