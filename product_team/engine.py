"""The loop: one decision of the PM agent, the deliverables it dispatched, their checks, the record.

The engine decides nothing about the product. It asks the PM agent what happens next and
carries that out. Each deliverable is made, checked by the program, and checked by its
checker; a failed check goes straight back to its maker, round after round, as long as each
round improves it. The PM agent sees a deliverable when it passed, when a round did not
improve it, or when a role stopped early.

What no agent can override: a deliverable is not ready while a check of the program or its
checker fails, a check is switched off only by a recorded waiver, and every call is
recorded. All state is saved after every decision and every call, so a run that is
interrupted continues from the last saved point.
"""
import concurrent.futures
import pathlib
import threading
import time

from . import checks, guard, plan as plans, prompts, queues, render, roles
from .harness import Call

STUCK = 5  # decisions in a row that the program rejected whole, after which the run stops and says so
BLOCKING = ("blocker", "major")
DECISION_KEYS = {"summary": "", "define_roles": [], "add_deliverables": [], "accept": [], "send_back": [], "dispatch": [],
                 "drop": [], "park": [], "waive_checks": [], "questions": [], "scope_proposals": [], "status": "continue",
                 "note_to_self": ""}


def fresh_run():
    return {"status": "new", "approved": False, "final": "", "decision_n": 0, "call_n": 0, "pending": [],
            "results": [], "news": [], "rejected": [], "rejected_in_a_row": 0, "known_tests": [], "no_progress": 0, "note": "",
            "replies_taken": 0}


def fresh_loop():
    """The state of one deliverable's rounds of making and checking. Saved after every call."""
    return {"round": 1, "phase": "make", "seen": [], "last_count": None, "feedback": None, "open_findings": [],
            "seconds": 0.0, "tokens": 0, "cost": 0.0, "files": [], "asked": [], "plan_points": [], "decisions": [],
            "not_checked": [], "left_behind": [], "texts": [], "made": None, "review": None}


class Engine:
    def __init__(self, project, harness, say=None, sleep=time.sleep):
        self.project, self.harness = project, harness
        self.say = say or (lambda text: None)
        self.sleep = sleep
        self.lock = threading.Lock()
        self.config = project.config()
        self.plan = project.load("plan", {})
        self.queue = project.load("queue", queues.empty())
        self.run_state = {**fresh_run(), **project.load("run", {})}
        self.defined = project.load("roles", {})
        self.without = set()  # roles and skills taken out, for an eval that measures what each one adds

    # ------------------------------------------------------------ state

    def take_replies(self):
        """Bring in what the user said from a command since the last time. The run is the only writer of the waiting list."""
        replies = self.project.replies()
        if len(replies) > self.run_state["replies_taken"]:
            queues.apply_replies(self.queue, replies[self.run_state["replies_taken"]:])
            self.run_state["replies_taken"] = len(replies)

    def save(self):
        p = self.project
        self.take_replies()
        p.save("plan", self.plan)
        p.save("queue", self.queue)
        p.save("run", self.run_state)
        p.save("roles", self.defined)
        p.page("plan.md", render.plan_page(self.plan))
        p.page("decisions.md", render.decisions_page(p.decisions()))
        p.page("queue.md", render.queue_page(self.queue))
        p.page("record.md", render.record_page(self.run_state, self.plan, self.queue))

    def note(self, text):
        self.run_state["note"] = text
        self.project.save("run", self.run_state)
        self.say(text)

    def model_for(self, role):
        defaults = self.harness.default_models()
        chosen = self.config.get("models", {})
        pick = chosen.get(role) or defaults.get(role) or chosen.get("default") or defaults.get("default") or {}
        return {"model": pick.get("model", ""), "effort": pick.get("effort", "")}

    def known_roles(self):
        return set(plans.CORE_ROLES) | set(roles.library()) | set(self.defined)

    def limits_for(self, writes, kind=""):
        """What a role may read, write and reach in one call. `writes` is notes, checks, project, or none."""
        rules = checks.write_rules(writes, kind, checks.protected_patterns(self.project.check_commands()))
        c = self.config
        return guard.limits(self.project.root, rules, may_read=c.get("may_read", []), hide=c.get("hide_also", []),
                            pass_env=c.get("pass_env", []))

    # ------------------------------------------------------------ one call, recorded

    def call(self, call, tag, loop=None, **labels):
        """Make one call. Wait at a usage limit for as long as it takes; give up on other failures after three tries."""
        waits = failures = 0
        while True:
            with self.lock:
                self.run_state["call_n"] += 1
                number = self.run_state["call_n"]
            call.record = str(self.project.call_folder(number, tag))
            out = self.harness.call(call)
            self.project.keep_call(call.record, call, out)
            with self.lock:
                tools = {}
                for a in out.actions:
                    tools[a["tool"]] = tools.get(a["tool"], 0) + 1
                self.project.event(
                    "call", number=number, ok=out.ok, error=out.error[:300], error_kind=out.error_kind,
                    cost_usd=out.cost, duration_s=round(out.seconds, 1), turns=out.turns, record=call.record, **labels,
                    tools=tools, tool_chars=sum(a.get("chars") or 0 for a in out.actions),
                    stopped=sum(not a["ok"] for a in out.actions),
                    **{"gen_ai.operation.name": "invoke_agent", "gen_ai.agent.name": call.role,
                       "gen_ai.request.model": call.model, "gen_ai.response.model": out.model, "effort": call.effort,
                       "gen_ai.usage.input_tokens": out.tokens_total_in, "gen_ai.usage.output_tokens": out.tokens_out,
                       "gen_ai.usage.cache_read.input_tokens": out.cache_read,
                       "gen_ai.usage.cache_creation.input_tokens": out.cache_write})
                for side in out.side_calls:
                    self.project.event("side_call", during=number, **labels, **side)
                for a in out.actions:
                    if not a["ok"]:  # what the guard stopped, with the reason the role was given
                        self.project.event("stopped", during=number, role=call.role, tool=a["tool"], target=a["target"][:200],
                                           why=a["why"][:300], **labels)
                if loop is not None:  # what this deliverable has used so far
                    loop["tokens"] += out.tokens_total_in + out.tokens_out + sum(
                        (s.get("tokens_in") or 0) + (s.get("tokens_out") or 0) for s in out.side_calls)
                    loop["cost"] += out.cost + sum(s.get("cost") or 0 for s in out.side_calls)
                    loop["seconds"] += out.seconds
            if out.ok:
                return out
            if out.error_kind == "limit":
                wait = max(out.retry_at - time.time(), 0) + 30 if out.retry_at else min(300 * 2 ** waits, 3600)
                waits += 1
                self.note(f"Waiting at a usage limit for about {max(round(wait / 60), 1)} minutes, then continuing.")
                self.sleep(wait)
                continue
            failures += 1
            if failures >= 3:
                return out
            self.sleep(5 * failures)

    # ------------------------------------------------------------ a decision

    def decide(self):
        """Ask the PM agent what happens next and apply it. Returns False if the PM agent could not be reached."""
        run = self.run_state
        self.take_replies()
        run["news"] += queues.news_for_pm(self.queue)
        message = prompts.pm_message(
            self.project.brief(), self.plan, self.project.decisions(), run["results"], run["news"],
            queues.waiting(self.queue), plans.open_work(self.plan), run["rejected"], roles.library(), self.defined,
            run["no_progress"], roles.skills())
        call = Call(role="pm", instructions=roles.decision_instructions(), message=message, workdir=str(self.project.root),
                    schema=roles.schema("decision"), tools=[], sandbox=False, **self.model_for("pm"))
        out = self.call(call, f"decision-{run['decision_n'] + 1}", decision=run["decision_n"] + 1)
        if not out.ok:
            self.note(f"The PM agent could not be reached: {out.error[:200]}")
            return False
        decision = {**DECISION_KEYS, **out.result}
        run["decision_n"] += 1
        applied = plans.apply(decision, self.plan, self.known_roles(), roles.skills())
        for spec in applied["defined"]:
            self.defined[spec["name"]] = spec
        for w in applied["waivers"]:
            queues.add_waiver(self.queue, w["step_id"], w["check"], w["reason"])
        for q in decision["questions"]:
            queues.add_question(self.queue, q["question"], q["working_assumption"], "the PM agent")
        for p in decision["scope_proposals"]:
            queues.add_proposal(self.queue, p["proposal"], p.get("reason", ""), "the PM agent")
        self.project.add_decision({**decision, "n": run["decision_n"], "rejected": applied["errors"]})
        self.project.event("decision", number=run["decision_n"], status=decision["status"], rejected=len(applied["errors"]),
                           added=[s["id"] for s in decision["add_deliverables"]], dispatched=[s["id"] for s, _ in applied["to_run"]],
                           accepted=[s["id"] for s in applied["accepted"]], sent_back=[s["id"] for s in applied["sent_back"]])
        moved = applied["to_run"] or applied["cleared"] or applied["accepted"]
        if moved:  # a decision that moved nothing keeps the results in front of the PM agent
            run["results"] = [{"id": s["id"], "title": s["title"], "who": prompts.who(s), "summary": "It now waits for your acceptance.",
                               "state": "READY: the checks that failed are waived"} for s in applied["cleared"]]
        run["news"], run["rejected"] = [], applied["errors"]
        run["rejected_in_a_row"] = run["rejected_in_a_row"] + 1 if applied["errors"] and not moved else 0
        run["pending"] = [[s["id"], instruction] for s, instruction in applied["to_run"]]
        run["no_progress"] += 1
        run["final"] = decision["status"] if decision["status"] in ("objectives_met", "all_waiting") and not applied["errors"] else ""
        self.say(f"Decision {run['decision_n']}: {decision['summary'][:300]}"
                 + "".join(f"\n  Accepted {s['id']}." for s in applied["accepted"])
                 + "".join(f"\n  Sent back {s['id']}: {s['sent_back'][:200]}" for s in applied["sent_back"])
                 + (f"\n  Rejected by the program: {'; '.join(applied['errors'])[:400]}" if applied["errors"] else ""))
        self.save()
        return True

    # ------------------------------------------------------------ making

    def _gather(self, step, loop, result, source):
        """Keep what a role reported that the PM agent or the user must see."""
        for key in ("plan_points", "decisions", "not_checked"):
            loop[key] += result.get(key, [])
        for q in result.get("questions", []):
            queues.add_question(self.queue, q["question"], q["working_assumption"], source)
        for o in result.get("outbox", []):
            item = queues.add_outbox(self.queue, o["action"], o["why"], source, o.get("command", ""), o.get("undo", ""))
            item["about"] = guard.describe(item["command"]) if item["command"] else []

    def _after(self, step, loop, result, writes, since, error, phase):
        """Run the program's own checks after a call, log them, and commit what the role left."""
        check_list, changes, left_behind = checks.after_step(
            step, self.project.root, result, writes, since, self.config, roles.HOME, self.run_state["known_tests"])
        if error:
            check_list.insert(0, {"id": "call", "ok": False, "detail": f"The call failed: {error[:300]}"})
        failed = [c for c in check_list if not c["ok"] and c["id"] not in step["waived"]]
        files = changes["changed"] + changes["added"] + changes["untracked"]
        loop["files"] = sorted(set(loop["files"]) | set(files))
        loop["left_behind"] += left_behind
        for c in check_list:
            self.project.event("check", step_id=step["id"], round=loop["round"], phase=phase, check=c["id"], ok=c["ok"],
                               detail=c["detail"][:300], waived=c["id"] in step["waived"])
        return failed, files

    def _group(self, step, loop):
        """Two written rounds. Returns (result, texts for the PM agent, error)."""
        members = [step["role"], *step["group"]]

        def one(role, round_number, views):
            composed = roles.compose(role, "views", self.defined, step.get("skills", []))
            call = Call(role=role, instructions=composed["instructions"],
                        message=prompts.group_message(step, role, round_number, views), workdir=str(self.project.root),
                        schema=roles.schema("view" if round_number == 1 else "response"),
                        tools=[t for t in composed["tools"] if t in ("read", "search")], sandbox=False,
                        limits=self.limits_for("none"), **self.model_for(role))
            return self.call(call, f"{step['id']}-round{round_number}-{role}", loop, step_id=step["id"], round=round_number, phase="group")

        folder = self.project.work / step["id"]
        folder.mkdir(parents=True, exist_ok=True)
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(members)) as pool:
            first = dict(zip(members, pool.map(lambda r: one(r, 1, None), members)))
            bad = [r for r, o in first.items() if not o.ok]
            if bad:
                return None, [], f"No view came back from: {', '.join(bad)}. {first[bad[0]].error[:200]}"
            views = {r: o.result.get("view", "") for r, o in first.items()}
            for r, text in views.items():
                (folder / f"view-{r}.md").write_text(text.strip() + "\n", encoding="utf-8")
            second = dict(zip(members, pool.map(lambda r: one(r, 2, views), members)))
        bad = [r for r, o in second.items() if not o.ok]
        if bad:
            return None, [], f"No response came back from: {', '.join(bad)}. {second[bad[0]].error[:200]}"
        responses = {r: o.result.get("response", "") for r, o in second.items()}
        for r, text in responses.items():
            (folder / f"response-{r}.md").write_text(text.strip() + "\n", encoding="utf-8")
        texts = [(f"View of the {r}", t) for r, t in views.items()] + \
                [(f"Response of the {r}, after reading the other views", t) for r, t in responses.items()]
        result = {"status": "done", "verdict": "none",
                  "summary": f"{len(members)} roles each gave a view and a response. They are in team/work/{step['id']}/. You decide.",
                  "questions": [q for o in first.values() for q in o.result.get("questions", [])]}
        return result, texts, ""

    def _role_call(self, step, role, kind, message_for, tag, loop, phase, can_ask):
        """One call to a role for this deliverable, with its tools, its sandbox and what it may ask."""
        composed = roles.compose(role, kind, self.defined, step.get("skills", []) if phase == "make" else (), self.without)
        ask = {n: {"summary": roles.summary(n, self.defined), "instructions": roles.compose(n, None, self.defined)["instructions"],
                   **self.model_for(n)} for n in can_ask if n not in self.without}
        browser = "browser" in composed["tools"] and bool(self.config.get("browser"))
        tools = [t for t in composed["tools"] if t != "web" or self.config.get("web", True)]  # the user may keep the team off the web
        web = "web" in tools
        message = message_for({n: a["summary"] for n, a in ask.items()}, browser, composed["writes"])
        if web:
            message += "\n" + "\n".join(prompts.web_lines(self.config.get("network_hosts", []), "shell" in tools))
        call = Call(role=role, instructions=composed["instructions"], message=message, workdir=str(self.project.root),
                    schema=roles.schema("role-result"), tools=tools, sandbox=bool(self.config.get("sandbox", True)),
                    network_hosts=self.config.get("network_hosts", []), can_ask=ask, browser=browser, sources=web,
                    limits=self.limits_for(composed["writes"], kind), **self.model_for(role))
        out = self.call(call, tag, loop, step_id=step["id"], round=loop["round"], phase=phase)
        self._keep_copies(out.side_calls)
        loop["asked"] += [s["asked"] for s in out.side_calls if s.get("tool") == "ask"]
        return (out.result or {}) if out.ok else {}, ("" if out.ok else out.error), composed["writes"]

    def _keep_copies(self, side_calls):
        """Remember which pages the source tool saved, so that the quote script counts only those as copies."""
        saved = [s for s in side_calls if s.get("tool") == "source" and s.get("ok")]
        if saved:
            with self.lock:
                copies = self.project.load("sources", {})
                copies.update({s["path"]: {k: s.get(k) for k in ("address", "asked", "fingerprint", "date", "title")} for s in saved})
                self.project.save("sources", copies)

    def _make(self, step, instruction, loop):
        """The maker's round: its call, then the program's checks. Returns (failed check ids, stopped)."""
        root = self.project.root
        since = checks.commit(root, f"Before {step['id']}, round {loop['round']}")
        step["attempts"] += 1
        if step["group"]:
            writes = "notes"
            result, loop["texts"], error = self._group(step, loop)
            result = result or {}
        else:
            floor = checks.describe_floor(step["kind"])
            result, error, writes = self._role_call(
                step, step["role"], step["kind"],
                lambda can_ask, browser, w: prompts.role_message(step, instruction, loop["feedback"], floor, can_ask, browser, w,
                                                                loop["round"], loop["open_findings"]),
                f"{step['id']}-r{loop['round']}-{step['role']}", loop, "make", step["can_ask"])
        failed, files = self._after(step, loop, result, writes, since, error, "make")
        self._gather(step, loop, result, f"the {step['role']} in {step['id']}")
        if not failed and step["kind"] in ("technology", "build"):
            self.run_state["known_tests"] = checks.test_files(root, self.project.check_commands())
        loop["made"] = {"summary": result.get("summary", ""), "outputs": result.get("outputs") or step["outputs"], "files": files,
                        "failed": failed, "verdict": result.get("verdict", "none"), "criteria": result.get("criteria", []),
                        "findings": result.get("findings", [])}
        self.save()
        checks.commit(root, f"{step['id']}, round {loop['round']}: made by the {step['role']}")
        return [c["id"] for c in failed], result.get("status") == "stopped"

    def _check(self, step, loop):
        """The checker's round. Returns (ids of checks the checker itself failed, stopped, passed, count of blocking problems)."""
        root, checker, made = self.project.root, step["checker"], loop["made"]
        since = checks.commit(root, f"Before the check of {step['id']}, round {loop['round']}")
        report = checks.quote_report(root, made["outputs"], roles.HOME) if checker["kind"] == "evidence-check" else ""
        floor = checks.describe_floor(checker["kind"])
        as_checked = {**step, "role": checker["role"], "kind": checker["kind"], "outputs": [], "group": []}
        result, error, writes = self._role_call(
            step, checker["role"], checker["kind"],
            lambda can_ask, browser, w: prompts.check_message(step, checker, loop["round"], made, loop["open_findings"], floor,
                                                             can_ask, browser, w, report),
            f"{step['id']}-r{loop['round']}-check-{checker['role']}", loop, "check",
            [step["role"]] if step["role"] != checker["role"] else [])
        failed, _ = self._after(as_checked, loop, result, writes, since, error, "check")
        self._gather(step, loop, result, f"the {checker['role']} checking {step['id']}")
        findings, criteria = result.get("findings", []), result.get("criteria", [])
        blocking = [f for f in findings if f["severity"] in BLOCKING]
        failed_criteria = [c for c in criteria if c["result"] == "failed"]
        passed = result.get("verdict") == "pass" and not failed_criteria and not failed
        loop["review"] = {"by": checker["role"], "kind": checker["kind"], "verdict": "pass" if passed else "fail", "criteria": criteria,
                          "findings": findings, "summary": result.get("summary", ""), "reports": result.get("outputs", []),
                          "failed": failed}
        step["verdict"], step["criteria"] = loop["review"]["verdict"], criteria
        self.save()
        checks.commit(root, f"{step['id']}, round {loop['round']}: checked by the {checker['role']}")
        return [c["id"] for c in failed], result.get("status") == "stopped", passed, max(len(blocking), len(failed_criteria), 1)

    # ------------------------------------------------------------ a deliverable, from start to ready

    def run_story(self, step, instruction):
        """Make, check and correct one deliverable until it is ready, stuck or stopped."""
        loop = step["loop"]
        if not loop:  # a new start; a loop that was interrupted is continued where it stopped
            loop = step["loop"] = fresh_loop()
            made = (step["last"] or {}).get("made")
            if step.get("to_check") and made and plans.checked(step):
                # A waiver cleared the checks of the program. What was made goes on to its checker, without a new round of making.
                loop.update(phase="check", made={**made, "failed": []})
            elif step["sent_back"]:
                loop["feedback"] = {"from": "pm", "unmet": step["sent_back"]}
            elif step["status"] in ("stuck", "stopped") and step["last"]:
                loop["feedback"] = {"from": "earlier", **{k: v for k, v in step["last"].items() if k != "made"}}
            step.update(sent_back="", failed_checks=[], verdict="", criteria=[], to_check=False)
        step["status"] = "running"
        self.save()
        self.say(f"  {step['id']} ({prompts.who(step)}) started.")
        end = None
        while not end:
            n = loop["round"]
            if loop["phase"] == "make":
                failed, stopped = self._make(step, instruction, loop)
                made = loop["made"]
                if stopped:
                    end = ("stopped", "")
                elif "call" in failed:
                    end = ("stuck", "The call to the " + step["role"] + " failed.")
                elif failed:
                    signature = "program:" + ",".join(sorted(failed))
                    if signature in loop["seen"]:
                        end = ("stuck", f"The same checks of the program failed again: {', '.join(failed)}.")
                    else:
                        loop["seen"].append(signature)
                        loop["feedback"] = {"from": "program", "checks": made["failed"], "summary": made["summary"]}
                        loop["round"] += 1
                        self.say(f"  {step['id']}: round {n} failed {', '.join(failed)}; back to the {step['role']}.")
                elif step["kind"] in plans.CHECK_KINDS and made["verdict"] == "fail" and "verdict" not in step["waived"]:
                    step["verdict"], step["criteria"] = "fail", made["criteria"]
                    end = ("stuck", "It is a check, and it ended with a failing verdict.")
                elif not plans.checked(step):
                    if step["kind"] in plans.CHECK_KINDS:
                        step["verdict"], step["criteria"] = made["verdict"], made["criteria"]
                    end = ("ready", "")
                else:
                    loop["phase"] = "check"
            else:
                checker = step["checker"]["role"]
                failed, stopped, passed, count = self._check(step, loop)
                review = loop["review"]
                if stopped:
                    end = ("stopped", "")
                elif failed:
                    end = ("stuck", f"The check by the {checker} could not be completed: {', '.join(failed)}.")
                elif passed:
                    end = ("ready", "")
                elif loop["last_count"] is not None and count >= loop["last_count"]:
                    end = ("stuck", f"The {checker} found {count} blocking problem(s), not fewer than the round before.")
                else:
                    blocking = [f for f in review["findings"] if f["severity"] in BLOCKING]
                    loop.update(last_count=count, open_findings=blocking, phase="make", round=n + 1,
                                feedback={"from": checker, "findings": blocking, "criteria": review["criteria"],
                                          "reports": review["reports"], "summary": review["summary"]})
                    self.say(f"  {step['id']}: the {checker} did not pass round {n} ({count} blocking); back to the {step['role']}.")
            self.save()
        self._finish(step, loop, *end)

    def _finish(self, step, loop, status, reason):
        run, made, review = self.run_state, loop["made"] or {}, loop["review"]
        rounds = loop["round"]
        words = {"ready": f"READY after {rounds} round(s)", "stuck": f"STUCK after {rounds} round(s): {reason}",
                 "stopped": "STOPPED EARLY"}[status]
        failed = made.get("failed", []) if status == "stuck" else []
        findings = (review or {}).get("findings", []) if review else made.get("findings", [])
        if status == "ready":  # what is left are points that did not block
            findings = [f for f in findings if f["severity"] not in BLOCKING]
            run["no_progress"] = 0
        record = {"id": step["id"], "title": step["title"], "who": prompts.who(step), "state": words, "seconds": round(loop["seconds"]),
                  "tokens": loop["tokens"], "files": len(loop["files"]),
                  "folders": len({str(pathlib.PurePosixPath(f).parent) for f in loop["files"]}),
                  "summary": made.get("summary", ""), "failed": failed, "check": review, "findings": findings,
                  "plan_points": loop["plan_points"], "decisions": loop["decisions"], "not_checked": loop["not_checked"],
                  "left_behind": loop["left_behind"], "asked": loop["asked"], "texts": loop["texts"]}
        if not review and step["kind"] in plans.CHECK_KINDS and made.get("criteria"):
            record["check"] = {"by": step["role"], "kind": step["kind"], "verdict": made["verdict"], "criteria": made["criteria"],
                               "reports": made.get("outputs", [])}
        step.update(status=status, rounds=step["rounds"] + rounds, loop=None, failed_checks=[c["id"] for c in failed],
                    last={"state": words, "summary": made.get("summary", ""), "checks": failed,
                          "findings": [f for f in findings if f["severity"] in BLOCKING],
                          # what its checker would be shown, should a waiver send it on to the check
                          "made": {k: made.get(k) for k in ("summary", "outputs", "files", "verdict", "criteria", "findings")} if made else None},
                    # what the record of the run, and so the final report, says about this piece of work
                    kept={"summary": made.get("summary", ""), "checked_by": (record["check"] or {}).get("by", ""),
                          "not_checked": loop["not_checked"], "choices": loop["decisions"], "plan_points": loop["plan_points"],
                          "open_points": [f for f in findings if f["severity"] not in BLOCKING],
                          "tokens": step.get("kept", {}).get("tokens", 0) + loop["tokens"],
                          "cost": round(step.get("kept", {}).get("cost", 0) + loop["cost"], 4),
                          "seconds": round(step.get("kept", {}).get("seconds", 0) + loop["seconds"]),
                          "files": record["files"], "folders": record["folders"]})
        run["results"].append(record)
        self.project.event("step", step_id=step["id"], role=step["role"], kind=step["kind"], status=status, rounds=rounds,
                           checker=(step["checker"] or {}).get("role", ""), verdict=step["verdict"], reason=reason,
                           duration_s=record["seconds"], tokens=loop["tokens"], cost_usd=round(loop["cost"], 4),
                           files_changed=record["files"], folders_changed=record["folders"],
                           failed_checks=step["failed_checks"])
        self.save()
        checks.commit(self.project.root, f"{step['id']} ({step['role']}, {step['kind']}): {status}")
        self.say(f"  {step['id']}: {words}.")

    # ------------------------------------------------------------ the loop

    def run(self, auto_approve=False, max_decisions=None):
        """Work until the objectives are met, everything left waits on the user, or a stop is asked for."""
        run = self.run_state
        self.project.request_stop(False)
        for line in checks.ensure_repo(self.project.root, self.config.get("ignore", ())):
            self.say(line)
        for step in self.plan.values():  # one that was in flight when the last run ended goes on from its last saved call
            if step["status"] == "running":
                step["status"] = "planned"
        self.take_replies()
        if run["final"] and queues.has_news(self.queue):
            run["final"] = ""  # the user replied: the PM agent decides again
        run["status"], run["note"], run["rejected_in_a_row"] = "running", "", 0
        self.save()
        decided = 0
        while True:
            if self.project.stop_requested():
                status = "paused"
                break
            if run["pending"]:
                if not run["approved"]:
                    if not auto_approve:
                        status = "plan_ready"
                        break
                    run["approved"] = True
                step_id, instruction = run["pending"][0]
                step = self.plan.get(step_id)
                if step and step["status"] in ("planned", "stuck", "stopped", "parked"):
                    waiting = plans.unmet(self.plan, step)
                    if waiting:  # it was to follow one that did not pass
                        run["results"].append({"id": step_id, "title": step["title"], "who": prompts.who(step), "summary": "",
                                               "state": f"NOT STARTED: it depends on {', '.join(waiting)}, which did not pass"})
                        self.say(f"  {step_id} was not started: {', '.join(waiting)} did not pass.")
                    else:
                        self.run_story(step, instruction)
                run["pending"].pop(0)
                self.save()
                continue
            if run["final"]:
                status = run["final"]
                break
            if max_decisions is not None and decided >= max_decisions:
                status = "paused"
                break
            decided += 1
            if not self.decide():
                status = "blocked"
                break
            if run["rejected_in_a_row"] >= STUCK:
                status = "blocked"
                self.note(f"The PM agent's last {STUCK} decisions were all rejected by the program, so the run stopped rather "
                          f"than repeat them. The last reasons: {' '.join(run['rejected'])[:600]} "
                          "Run again to let it try again, or tell it what to do with the comment command.")
                break
        run["status"] = status
        self.project.event("run", status=status, decisions=run["decision_n"])
        self.save()
        checks.commit(self.project.root, f"Team state: {status}", ["team"])
        return status
