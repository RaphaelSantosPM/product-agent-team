"""The living plan: its deliverables, their statuses, and what a decision of the PM agent may do to them.

Pure rules. No files, no calls, no printing. The plan is a dictionary of deliverables by id, in
the order they were added. A deliverable that is a working slice of the product is a story.
In the code one deliverable is called a `step`.

Statuses of a deliverable:
  planned   not started, or sent back by the PM agent
  running   being made or checked (seen on disk only after a crash)
  ready     it passed the program's checks and its checker; the PM agent has not accepted it yet
  done      the PM agent accepted it against its goal
  stuck     a round of making and checking did not improve it, or a call failed; the PM agent decides
  stopped   a role stopped early and handed back
  parked    set aside by the PM agent
  dropped   removed by the PM agent
"""

CORE_ROLES = ("pm", "researcher", "designer", "builder", "qa")
OPEN = ("planned", "running", "ready", "stuck", "stopped")
# What a deliverable must be before one that depends on it starts.
MET = ("ready", "done")
# Kinds whose result is a verdict on someone else's work.
CHECK_KINDS = ("evidence-check", "design-check", "structure-check", "user-check")
# The checker the program adds when a deliverable of this kind names none.
FLOOR_CHECKER = {"findings": {"role": "qa", "kind": "evidence-check"}, "build": {"role": "qa", "kind": "user-check"}}
LISTS = ("group", "can_ask", "skills", "acceptance", "inputs", "outputs", "depends_on")
FIELDS = ("id", "title", "role", "group", "can_ask", "skills", "kind", "goal", "acceptance", "inputs", "outputs", "checker",
          "depends_on")


def checker_of(spec):
    """The checker a deliverable gets: the one named, or the floor for its kind, or none. A group has none."""
    if spec.get("group"):
        return None
    named = spec.get("checker") or {}
    if named.get("role") and named.get("kind"):
        return {"role": named["role"], "kind": named["kind"]}
    floor = FLOOR_CHECKER.get(spec.get("kind"))
    return dict(floor) if floor else None


def new_step(spec):
    step = {k: spec.get(k, [] if k in LISTS else "") for k in FIELDS}
    step["checker"] = checker_of(spec)
    step.update(status="planned", attempts=0, rounds=0, failed_checks=[], waived=[], last=None, loop=None,
                sent_back="", accepted_because="", verdict="", criteria=[], kept={}, to_check=False)
    return step


def checked(step):
    """True if this deliverable is checked by another role before the PM agent sees it."""
    return bool(step.get("checker")) and "checker" not in step["waived"]


def unmet(plan, step, before=()):
    """The dependencies of a deliverable that have not passed their checks, leaving out those that will run before it."""
    return [dep for dep in step["depends_on"] if plan.get(dep, {}).get("status") not in MET and dep not in before]


def waivable(step):
    """The ids of the checks of this deliverable that a waiver may name now."""
    ids = list(step["failed_checks"])
    if step.get("checker") and "checker" not in step["waived"] and step["status"] not in ("ready", "done", "dropped"):
        ids.append("checker")
    if step["status"] == "stuck" and step["verdict"] == "fail" and "verdict" not in step["waived"]:
        ids.append("verdict")
    return ids


def open_work(plan):
    """What stands between the plan and "objectives met", as sentences with ids."""
    out = []
    for s in plan.values():
        if s["status"] == "ready":
            out.append(f"{s['id']} passed its checks and waits for you: accept it, or send it back saying what of its goal is not met.")
        elif s["status"] == "stuck":
            ids = ", ".join(f"`{c}`" for c in waivable(s))
            out.append(f"{s['id']} is stuck. Change the approach, its size or the help and dispatch it again, park it, or drop it."
                       + (f" Checks a waiver may name: {ids}." if ids else ""))
        elif s["status"] == "stopped":
            out.append(f"{s['id']} stopped early. Read its plan point and decide.")
        elif s["status"] in ("planned", "running"):
            out.append(f"{s['id']} is planned and has not passed. Dispatch it, park it or drop it.")
    return out


def apply(decision, plan, known_roles, known_skills=None):
    """Validate a decision against the plan and apply its valid parts.

    Returns a dictionary:
      errors      what the program rejected, as sentences for the PM agent
      to_run      [(step, instruction)] in the order given
      cleared     deliverables that a waiver turned from stuck to ready
      to_check    deliverables whose failed checks of the program were waived before their checker saw them: they go on to it
      accepted    deliverables the PM agent accepted
      sent_back   deliverables the PM agent did not accept
      defined     specialists this decision defined
      waivers     the waivers that took effect
    """
    errors, cleared, defined, waivers, accepted, sent_back, to_check = [], [], [], [], [], [], []
    known = set(known_roles)

    for r in decision.get("define_roles", []):
        if r["name"] in known:
            errors.append(f"define_roles: a role named {r['name']} already exists.")
        else:
            known.add(r["name"])
            defined.append(r)

    for spec in decision.get("add_deliverables", []):
        if spec["id"] in plan:
            errors.append(f"add_deliverables: the id {spec['id']} already exists.")
            continue
        checker = checker_of(spec)
        named = [spec["role"], *spec.get("group", []), *spec.get("can_ask", []), *([checker["role"]] if checker else [])]
        unknown = sorted({r for r in named if r not in known})
        if unknown:
            errors.append(f"add_deliverables: {spec['id']} names a role that does not exist: {', '.join(unknown)}.")
            continue
        if spec["role"] in spec.get("group", []):
            errors.append(f"add_deliverables: in {spec['id']} the role {spec['role']} is also listed in its own group.")
            continue
        if checker and checker["role"] == spec["role"]:
            errors.append(f"add_deliverables: in {spec['id']} the {spec['role']} would check its own work. Name another role as checker.")
            continue
        if checker and checker["kind"] not in CHECK_KINDS:
            errors.append(f"add_deliverables: in {spec['id']} the checker's kind must be one of: {', '.join(CHECK_KINDS)}.")
            continue
        no_skill = sorted(set(spec.get("skills", [])) - set(known_skills)) if known_skills is not None else []
        if no_skill:
            errors.append(f"add_deliverables: {spec['id']} names a skill that does not exist: {', '.join(no_skill)}. "
                          f"The skills are: {', '.join(sorted(known_skills))}.")
            continue
        plan[spec["id"]] = new_step(spec)
    for step in plan.values():
        for dep in step["depends_on"]:
            if dep not in plan:
                errors.append(f"{step['id']} depends on {dep}, which does not exist.")

    for x in decision.get("drop", []):
        step = plan.get(x["id"])
        if not step:
            errors.append(f"drop: there is no deliverable {x['id']}.")
        elif step["status"] == "done":
            errors.append(f"drop: {x['id']} is already accepted.")
        else:
            step["status"] = "dropped"
    for x in decision.get("park", []):
        step = plan.get(x["id"])
        if not step:
            errors.append(f"park: there is no deliverable {x['id']}.")
        elif step["status"] in ("done", "dropped"):
            errors.append(f"park: {x['id']} is {step['status']}.")
        else:
            step["status"] = "parked"

    for w in decision.get("waive_checks", []):
        step = plan.get(w["step_id"])
        if not step:
            errors.append(f"waive_checks: there is no deliverable {w['step_id']}.")
            continue
        check, names = w["check"].strip().strip("`"), waivable(step)
        if check not in names:
            errors.append(f"waive_checks: '{check}' is not a check of {step['id']} that can be waived now"
                          + (f". Its ids are: {', '.join(names)}." if names else ", which has none.") + " Nothing was waived.")
            continue
        step["waived"].append(check)
        waivers.append(w)
        still_failing = [c for c in step["failed_checks"] if c not in step["waived"]]
        blocked_by_checker = step["verdict"] == "fail" and not ({"checker", "verdict"} & set(step["waived"]))
        if step["status"] == "stuck" and not still_failing and not blocked_by_checker:
            if checked(step) and not step["verdict"]:
                # A waiver names one check. The checker has not seen this work yet, and only a waiver of `checker` skips it.
                step.update(status="planned", to_check=True)
                to_check.append(step)
            else:
                step["status"] = "ready"
                cleared.append(step)

    for x in decision.get("accept", []):
        step = plan.get(x["id"])
        if not step:
            errors.append(f"accept: there is no deliverable {x['id']}.")
        elif step["status"] != "ready":
            errors.append(f"accept: {x['id']} is {step['status']}. Only a deliverable that passed its checks can be accepted.")
        else:
            step.update(status="done", accepted_because=x.get("because", ""))
            accepted.append(step)
    for x in decision.get("send_back", []):
        step = plan.get(x["id"])
        if not step:
            errors.append(f"send_back: there is no deliverable {x['id']}.")
        elif step["status"] not in ("ready", "done"):
            errors.append(f"send_back: {x['id']} is {step['status']}. Use dispatch for a deliverable that has not passed its checks.")
        elif not x.get("unmet", "").strip():
            errors.append(f"send_back: say what of the goal of {x['id']} is not met.")
        else:
            step.update(status="planned", sent_back=x["unmet"].strip(), accepted_because="")
            sent_back.append(step)

    to_run = []
    for x in decision.get("dispatch", []):
        step = plan.get(x["id"])
        if not step:
            errors.append(f"dispatch: there is no deliverable {x['id']}.")
        elif step["status"] in ("done", "dropped"):
            errors.append(f"dispatch: {x['id']} is {step['status']}. Add a new deliverable for new work.")
        elif step["status"] == "ready":
            errors.append(f"dispatch: {x['id']} passed its checks. Accept it, or send it back saying what of its goal is not met.")
        elif unmet(plan, step, before=[s["id"] for s, _ in to_run]):
            waiting = unmet(plan, step, before=[s["id"] for s, _ in to_run])
            errors.append(f"dispatch: {x['id']} depends on {', '.join(waiting)}, which has neither passed its checks nor been dispatched before it.")
        elif any(s is step for s, _ in to_run):
            errors.append(f"dispatch: {x['id']} is listed twice.")
        else:
            to_run.append((step, x.get("instruction", "")))
    for step in [*sent_back, *to_check]:  # these are worked on again without a separate dispatch
        if not any(s is step for s, _ in to_run):
            to_run.insert(0, (step, ""))

    status = decision.get("status")
    if status == "continue" and not to_run and not cleared:
        errors.append("The status is 'continue' but nothing valid was dispatched.")
    if status == "objectives_met":
        if to_run:
            errors.append("The status is 'objectives_met' but work was dispatched. Decide again when it has finished.")
        still = [s["id"] for s in plan.values() if s["status"] in OPEN and not any(t is s for t, _ in to_run)]
        if still:
            errors.append(f"The status is 'objectives_met' but these are open: {', '.join(still)}. "
                          "Accept what is ready; finish, park or drop the rest.")
    return {"errors": errors, "to_run": to_run, "cleared": cleared, "accepted": accepted, "sent_back": sent_back,
            "defined": defined, "waivers": waivers, "to_check": to_check}
