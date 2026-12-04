"""Context analysis for individual match events. Pure functions, no network.
Describes the SITUATION around an event, not why a player acted."""
from analysis import chronological

MAJOR = ("goal", "card", "var")
DECIDED_MARGIN = 4


def _key(player_id, name):
    return player_id if player_id is not None else name


def ordinal(n):
    suffix = ("th" if 10 <= n % 100 <= 20
              else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th"))
    return f"{n}{suffix}"


def phase(minute, extra):
    if minute > 90: return "extra time"
    if minute == 90 and extra: return "second-half stoppage time"
    if minute == 45 and extra: return "first-half stoppage time"
    if minute <= 15: return "opening 15 minutes"
    if minute <= 40: return "first half"
    if minute <= 45: return "end of first half"
    if minute <= 55: return "start of second half"
    if minute <= 75: return "second half"
    return "closing stages"


def _when(event):
    if event["extra"]:
        return f"in stoppage time ({event['clock']})"
    return f"in the {ordinal(event['minute'])} minute"


def _other(side):
    return "away" if side == "home" else "home"


def _side(event, fixture):
    home = fixture["teams"]["home"]
    away = fixture["teams"]["away"]
    tid = event["team_id"]
    if tid is not None and tid in (home.get("id"), away.get("id")):
        return "home" if tid == home.get("id") else "away"
    if event["team"] == home["name"]:
        return "home"
    if event["team"] == away["name"]:
        return "away"
    return None


def _is_own_goal(event):
    return "own goal" in (event["detail"] or "").lower()


def _is_scoring(event):
    detail = (event["detail"] or "").lower()
    comments = (event["comments"] or "").lower()
    return (event["type"] == "goal"
            and "missed" not in detail
            and "shootout" not in comments)


def _credit(event, side, mode):
    if _is_own_goal(event) and mode == "opponent":
        return _other(side)
    return side


def _tally(events, fixture, mode):
    totals = {"home": 0, "away": 0}
    for event in events:
        side = _side(event, fixture)
        if side and _is_scoring(event):
            totals[_credit(event, side, mode)] += 1
    return (totals["home"], totals["away"])


def own_goal_mode(events, fixture):
    """Pick own-goal credit mode matching the official score."""
    has_own = any(
        _is_own_goal(e) and _is_scoring(e) for e in events
    )
    if not has_own:
        return "opponent", None
    target = (
        fixture["goals"]["home"] or 0,
        fixture["goals"]["away"] or 0,
    )
    for mode in ("opponent", "team"):
        if _tally(events, fixture, mode) == target:
            return mode, None
    return ("opponent",
            "Goal events do not add up to the official"
            " score, so own-goal credit is assumed.")


def significance(before, scorer):
    diff = before[scorer] - before[_other(scorer)]
    if before["home"] + before["away"] == 0: return "opening goal"
    if diff == -1: return "equalizer"
    if diff == 0: return "go-ahead goal"
    if diff >= 1: return "extends lead"
    return "reduces deficit"


def game_state(score, side):
    if side is None:
        return None
    margin = score[side] - score[_other(side)]
    if margin > 0: label = "leading"
    elif margin < 0: label = "trailing"
    else: label = "level"
    return {"for_team": label, "margin": abs(margin)}


def _state_text(score, side, names):
    state = game_state(score, side)
    if state is None:
        return None
    if state["for_team"] == "level":
        return (f"the score was level at "
                f"{score['home']}-{score['away']}")
    opp = _other(side)
    return (f"{names[side]} were {state['for_team']} "
            f"{score[side]}-{score[opp]}")


def _goal_headline(sig, team, when_text, after_txt, trailing_for):
    if sig == "equalizer":
        line = (f"{team} equalize {when_text},"
                f" making it {after_txt}")
        if trailing_for:
            line += (f", ending {trailing_for}"
                     " minutes of trailing.")
        else:
            line += "."
        return line
    headlines = {
        "opening goal": f"{team} score first {when_text}.",
        "go-ahead goal": (f"{team} take the lead"
                          f" {when_text}, {after_txt}."),
        "extends lead": (f"{team} extend their lead"
                         f" to {after_txt} {when_text}."),
        "reduces deficit": (f"{team} pull a goal back"
                            f" {when_text},"
                            f" making it {after_txt}."),
    }
    return headlines[sig]


def _goal_timing_insights(event, ctx, insights):
    if ctx["last_goal_min"] is not None:
        gap = event["minute"] - ctx["last_goal_min"]
        event["minutes_since_previous_goal"] = gap
        if gap <= 5:
            insights.append(
                f"Comes only {gap} minute(s)"
                " after the previous goal."
            )
    half_end = ("end of first half", "first-half stoppage time")
    if event["phase"] in half_end:
        insights.append("Scored just before half-time.")
    if event["phase"] == "start of second half":
        insights.append("Scored shortly after half-time.")
    late = ("closing stages", "second-half stoppage time")
    decisive = ("equalizer", "go-ahead goal")
    if event["phase"] in late and event["significance"] in decisive:
        insights.append(
            "A late goal that changes who is ahead."
        )


def _goal_tally_insights(event, scoring_side, scoring_team,
                         ctx, insights):
    ctx["team_goals"][scoring_side] += 1
    team_total = ctx["team_goals"][scoring_side]
    event["team_goals_in_match"] = team_total
    if team_total >= 3:
        insights.append(
            f"{scoring_team}'s {ordinal(team_total)}"
            " goal of the match."
        )
    if _is_own_goal(event):
        return
    player_key = _key(event["player_id"], event["player"])
    goal_count = ctx["player_goals"].get(player_key, 0) + 1
    ctx["player_goals"][player_key] = goal_count
    event["player_goals_in_match"] = goal_count
    if goal_count == 2:
        insights.append(
            f"Second goal of the match"
            f" for {event['player']} (a brace)."
        )
    elif goal_count == 3:
        insights.append(
            f"Third goal of the match"
            f" for {event['player']},"
            " completing a hat-trick."
        )
    elif goal_count > 3:
        insights.append(
            f"{ordinal(goal_count)} goal of the match"
            f" for {event['player']}."
        )
    if event["assist"]:
        assist_key = _key(event["assist_id"], event["assist"])
        assist_count = (
            ctx["player_assists"].get(assist_key, 0) + 1
        )
        ctx["player_assists"][assist_key] = assist_count
        event["assist_count_in_match"] = assist_count
        if assist_count >= 2:
            insights.append(
                f"{event['assist']}'s"
                f" {ordinal(assist_count)}"
                " assist of the match."
            )


def _annotate_goal(event, side, before, ctx):
    scoring_side = ctx["scorer_at"][event["index"]]
    scoring_team = ctx["names"][scoring_side]
    sig = significance(before, scoring_side)
    lead_side, lead_min = ctx["lead"]
    trailing_for = None
    if sig == "equalizer" and lead_side == _other(scoring_side):
        trailing_for = event["minute"] - lead_min
    ctx["score"][scoring_side] += 1
    score = ctx["score"]
    after_txt = f"{score['home']}-{score['away']}"
    insights = [_goal_headline(
        sig, scoring_team, _when(event),
        after_txt, trailing_for,
    )]
    event["significance"] = sig
    event["scoring_team"] = scoring_team
    if _is_own_goal(event):
        insights.append(
            f"Own goal by {event['player']};"
            f" the goal is credited to {scoring_team}."
        )
    elif "penalty" in (event["detail"] or "").lower():
        insights.append("Scored from the penalty spot.")
    elif event["assist"]:
        insights.append(f"Assisted by {event['assist']}.")
    _goal_timing_insights(event, ctx, insights)
    _goal_tally_insights(
        event, scoring_side, scoring_team, ctx, insights,
    )
    event["margin_after"] = abs(score["home"] - score["away"])
    if event["margin_after"] >= DECIDED_MARGIN:
        insights.append(
            f"The margin is now"
            f" {event['margin_after']} goals."
        )
    ctx["last_goal_min"] = event["minute"]
    leader = None
    if score["home"] > score["away"]:
        leader = "home"
    elif score["away"] > score["home"]:
        leader = "away"
    if leader != ctx["lead"][0]:
        ctx["lead"] = (leader, event["minute"])
    return insights


def _annotate_missed_goal(event, side, before, who):
    insights = [f"{who} misses a penalty {_when(event)}."]
    if side:
        labels = {
            "opening goal": "an opening goal",
            "equalizer": "an equalizer",
            "go-ahead goal": "a go-ahead goal",
            "extends lead": "a goal extending the lead",
            "reduces deficit": "a goal reducing the deficit",
        }
        sig = significance(before, side)
        insights.append(
            f"Scoring would have been {labels[sig]}."
        )
    event["significance"] = "penalty missed"
    return insights


def _card_sending_off(event, side, who, detail_lower, ctx):
    names = ctx["names"]
    men = 11 - ctx["reds"][side]
    event["men_on_pitch"] = men
    insights = [
        f"{who} is sent off {_when(event)},"
        f" leaving {names[side]} with {men} players."
    ]
    if "second yellow" in detail_lower:
        insights.append("This was a second booking.")
    if event["minute"] <= 90:
        remaining = max(0, 90 - event["minute"])
        event["minutes_remaining"] = remaining
        insights.append(
            f"About {remaining} minutes"
            " of normal time remained."
        )
    since = {"home": 0, "away": 0}
    for idx, scoring_side in ctx["scorer_at"].items():
        if idx > event["index"]:
            since[scoring_side] += 1
    event["after_effect"] = {
        "minutes_played_since": max(
            0, ctx["elapsed"] - event["minute"],
        ),
        "goals_since": dict(since),
    }
    if since["home"] or since["away"]:
        insights.append(
            f"Since then: {names['home']} {since['home']},"
            f" {names['away']} {since['away']}"
            " (goals scored)."
        )
    else:
        insights.append(
            "Since then: neither side has scored."
        )
    return insights


def _annotate_card(event, side, who, ctx):
    detail_lower = (event["detail"] or "").lower()
    player_key = _key(event["player_id"], event["player"])
    cards_before = ctx["player_cards"].get(player_key, 0)
    event["player_cards_before"] = cards_before
    ctx["player_cards"][player_key] = cards_before + 1
    sent_off = (
        "red" in detail_lower
        or "second yellow" in detail_lower
    )
    if side and not sent_off:
        ctx["yellows"][side] += 1
    if side and sent_off:
        ctx["reds"][side] += 1
    if side:
        event["team_cards"] = {
            "yellow": ctx["yellows"][side],
            "red": ctx["reds"][side],
        }
    if sent_off and side:
        return _card_sending_off(
            event, side, who, detail_lower, ctx,
        )
    insights = [f"{who} is booked {_when(event)}."]
    if side and ctx["yellows"][side] >= 3:
        total = ctx["yellows"][side]
        team_name = ctx["names"][side]
        insights.append(
            f"{team_name}'s {ordinal(total)}"
            " yellow card of the match."
        )
    return insights


def build_timeline(fixture, raw_events):
    events = chronological(raw_events)
    mode, note = own_goal_mode(events, fixture)
    names = {
        "home": fixture["teams"]["home"]["name"],
        "away": fixture["teams"]["away"]["name"],
    }
    last_min = events[-1]["minute"] if events else 0
    elapsed = (
        fixture["fixture"]["status"].get("elapsed")
        or last_min
    )
    ctx = {
        "names": names,
        "elapsed": elapsed,
        "scorer_at": {
            e["index"]: _credit(e, _side(e, fixture), mode)
            for e in events
            if _side(e, fixture) and _is_scoring(e)
        },
        "score": {"home": 0, "away": 0},
        "reds": {"home": 0, "away": 0},
        "yellows": {"home": 0, "away": 0},
        "player_cards": {},
        "player_goals": {},
        "player_assists": {},
        "team_goals": {"home": 0, "away": 0},
        "last_goal_min": None,
        "lead": (None, 0),
    }
    for event in events:
        side = _side(event, fixture)
        before = dict(ctx["score"])
        event["side"] = side
        event["phase"] = phase(
            event["minute"], event["extra"],
        )
        event["score_before"] = before
        event["game_state"] = game_state(before, side)
        who = (f"{event['player']} ({event['team']})"
               if event["player"] else event["team"])
        state = (_state_text(before, side, names)
                 if side else None)
        if (event["type"] == "goal"
                and event["index"] in ctx["scorer_at"]):
            insights = _annotate_goal(
                event, side, before, ctx,
            )
        elif event["type"] == "goal":
            insights = _annotate_missed_goal(
                event, side, before, who,
            )
        elif event["type"] == "card":
            insights = _annotate_card(
                event, side, who, ctx,
            )
        elif event["type"] == "var":
            insights = [
                f"VAR decision {_when(event)}:"
                f" {event['detail']}."
            ]
        elif event["type"] == "substitution":
            insights = [
                f"Substitution for {event['team']}"
                f" {_when(event)}."
            ]
        else:
            detail = event["detail"] or "Event"
            insights = [f"{detail} {_when(event)}."]
        if state and event["type"] != "goal":
            insights.append(f"At the time, {state}.")
        event["score_after"] = dict(ctx["score"])
        event["headline"] = insights[0]
        event["insights"] = insights[1:]
    if note and events:
        events[0]["note"] = note
    return events
