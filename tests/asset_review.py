"""Run from the repository root with PYTHONPATH=. python tests/asset_review.py.

Standalone Docassemble 1.10.26 process with AssemblyLine, ALToolbox and
en_US.UTF-8. No web server or interview sessions. Pass an output directory
to save the fictional review Markdown and selected property statement fields.
"""

import json
import locale
from pathlib import Path
import sys
from unittest.mock import Mock

import pluggy
import yaml
from docassemble.base.plugin_manager import pm

hook = pluggy.HookimplMarker("docassemble")


class LocalServer:
    """Supply locale and inert edit links without a web app or Redis."""

    @hook
    def get_configuration(self):
        return {"button colors": {}}

    @hook
    def get_default_language(self):
        return "en"

    @hook
    def get_default_locale(self):
        return "en_US.UTF-8"

    @hook
    def get_default_country(self):
        return "US"

    @hook
    def get_main_page_parts(self):
        return {}

    @hook
    def get_button_class_prefix(self):
        return "btn-"

    @hook
    def get_server_redis(self):
        return Mock()

    @hook
    def url_finder(self, file_reference, kwargs):
        return "/interview"


if __name__ == "__main__":
    pm.register(LocalServer())


from docassemble.base import parse
from docassemble.base.thread_context import (
    empty_globals,
    global_context,
    user_dict_context,
)
from docassemble.base.util import Individual, currency, defined, showifdef
from docassemble.MODivorceForms.al_income import ALAssetList
from docassemble.AssemblyLine.al_document import ALDocument
from docassemble.ALToolbox.misc import thousands
from docassemble_mako.template import Template

questions = Path("docassemble/MODivorceForms/data/questions")
shared = list(yaml.safe_load_all((questions / "shared.yml").read_text()))
statement = list(yaml.safe_load_all((questions / "property_statement.yml").read_text()))


def gather(state, marker):
    (block,) = [b for b in shared if b and marker in b.get("code", "")]
    exec(compile(block["code"], "shared.yml: " + marker, "exec"), state)


def review(state):
    assets = next(
        b
        for b in shared
        if b
        and b.get("table") == "x.table"
        and b.get("generic object") == "ALAssetList"
    )
    debts = next(b for b in shared if b and b.get("table") == "joint_debts.table")
    screen = next(
        b.copy() for b in shared if b and b.get("id") == "review all joint assets"
    )
    # Show the two real review tables together for the secured loan fixture.
    if state["joint_debts"]:
        screen["subquestion"] += "\n${ joint_debts.table }\n"
    interview = parse.Interview()
    content = yaml.safe_dump_all(
        [
            {"modules": ["docassemble.MODivorceForms.al_income"]},
            assets,
            debts,
            screen,
            {"mandatory": True, "code": "joint_assets.review_items"},
        ]
    )
    interview.read_from(
        parse.InterviewSourceString(
            package="docassemble.MODivorceForms", path="assets.yml", content=content
        )
    )
    status = parse.InterviewStatus(
        current_info={
            "yaml_filename": "assets.yml",
            "url": "http://localhost/",
            "user": {
                "is_authenticated": False,
                "device_id": "fixture",
                "the_user_id": "fixture",
                "session_uid": "fixture",
            },
        }
    )
    interview.assemble(state, status)
    assert status.question_text == "Review all assets"
    return status.subquestion_text


def statement_fields(state):
    state.update(
        i="redacted",
        property_statement_attachment={
            "redacted": ALDocument("statement", has_addendum=True)
        },
    )
    exec(
        next(
            b
            for b in statement
            if b and b.get("id") == "property statement overflow fields"
        )["code"],
        state,
    )
    attachment = next(
        b["attachment"]
        for b in statement
        if b and "pdf template file" in b.get("attachment", {})
    )
    fields = {k: v for field in attachment["fields"] for k, v in field.items()}
    keys = [
        "petitioner_other_asset_yes",
        "petitioner_other_asset_no",
        "petitioner_debt_1",
        "petitioner_debt_balance_1",
        "petitioner_monthly_payment_1",
        "petitioner_debt_type_1",
        "petitioner_debt_marital_1",
    ]
    for n in ("1", "2"):
        keys.extend(
            [
                "petitioner_property_item" + n,
                "petitioner_market_value" + n,
                "petitioner_amount_owed_property" + n + "_yes",
                "petitioner_amount_owed_property" + n + "_no",
                f"petitioner_property{n}_marital",
                f"petitioner_property{n}_possession_petitioner",
            ]
        )
    return {k: Template(fields[k]).render(**state).strip() for k in keys}


def run(case, *, incomplete=None):
    state = parse.get_initial_dict()
    state.update(
        defined=defined, showifdef=showifdef, currency=currency, thousands=thousands
    )
    lists = """
        real_estate vehicles bank_assets securities personal_goods retirement_accounts
        life_insurance interests_in_trust interest_in_contract interest_in_litigation
        farm debts_owed_to_you businesses other_assets debts joint_debts joint_assets
        secured_debts
    """
    for name in lists.split():
        state[name] = ALAssetList(name, auto_gather=False, gathered=True)
    for role, first in [("petitioner", "Robin"), ("respondent", "Sam")]:
        party = state[role] = Individual(role)
        party.name.first, party.name.last = first, "Example"
        for attr in ("assets_owned", "assets_award", "debts_owned", "debts_award"):
            party.initializeAttribute(attr, ALAssetList, auto_gather=False)
    person = state["petitioner"]
    state.update(users=[person], other_parties=[party], i=0)
    owner = person.name.full()
    common = dict(
        marital_property="Marital",
        has_possession=owner,
        recommended_award=owner,
        complete=True,
    )
    with user_dict_context(state):
        if case != "other":
            state["personal_goods"].appendObject(
                source="tools",
                display_name="Tools",
                market_value=300,
                ownership=owner,
                is_amount_owed=False,
                **common,
            )
        if case != "control":
            item = state["other_assets"].appendObject(
                description="Kiln",
                market_value=1200,
                is_amount_owed=case == "mixed",
                **common,
            )
            if case == "mixed":
                (
                    item.balance,
                    item.monthly_payment,
                    item.lender,
                    item.recommended_debt,
                ) = (240, 20, "Example Credit", owner)
                item.security = item.security_description_template
            exec(
                next(b for b in shared if b and b.get("id") == "describe other_asset")[
                    "validation code"
                ],
                state,
            )
        state["x"] = person
        for marker in (
            "joint_assets.clear()",
            "users[0].assets_award.clear()",
            "secured_debts.clear()",
            "joint_debts.clear()",
            "x.debts_award.clear()",
        ):
            gather(state, marker)
        if incomplete:
            # Only the review permits incomplete rows. Do not send these to the PDF.
            state["personal_goods"][0].market_value = 0
            if incomplete == "missing":
                del item.market_value
                del item.balance
            else:
                item.market_value = None
                item.balance = ""
            text = review(state)
            assert "|Tools|$0.00|" in text
            assert "|Kiln||" in text
            assert "|Example Credit Loan||$20.00|" in text
            print(f"{incomplete} amounts blank, zero displayed")
            return
        text = review(state)
        fields = statement_fields(state)
        if len(sys.argv) > 1:
            out = Path(sys.argv[1])
            out.mkdir(parents=True, exist_ok=True)
            (out / f"{case}.json").write_text(
                json.dumps(dict(review=text, fields=fields), indent=2)
            )

        sources, total = {
            "control": (["tools"], 300),
            "other": (["other_assets"], 1200),
            "mixed": (["tools", "other_assets"], 1500),
        }[case]
        for assets in (state["joint_assets"], person.assets_award, person.assets_owned):
            assert [a.source for a in assets] == sources
            assert assets.market_value() == total
        assert fields["petitioner_other_asset_yes"] == str(case != "control")
        assert fields["petitioner_other_asset_no"] == str(case == "control")
        for n, source in enumerate(sources, 1):
            label, amount = (
                ("Tools", "$300.00") if source == "tools" else ("Kiln", "$1,200.00")
            )
            assert fields[f"petitioner_property_item{n}"] == label
            assert fields[f"petitioner_market_value{n}"] == amount
            assert fields[f"petitioner_amount_owed_property{n}_yes"] == str(
                case == "mixed" and source == "other_assets"
            )
            assert (
                f"|{label}|{amount}|" in text
            ), f"{case}: missing {label} {amount} on review"
        if case == "mixed":
            assert (
                state["secured_debts"].elements == person.debts_award.elements == [item]
            )
            assert fields["petitioner_debt_1"] == "Example Credit Loan"
            assert fields["petitioner_debt_balance_1"] == "$240.00"
            assert fields["petitioner_monthly_payment_1"] == "$20.00"
            assert fields["petitioner_debt_type_1"] == "Kiln"
            assert "|Example Credit Loan|$240.00|$20.00|Kiln|" in text
        else:
            assert not state["joint_debts"] and not person.debts_award
            assert not fields["petitioner_debt_balance_1"]
        print(f"{case}: {sources}, value {total}, debts {len(person.debts_award)}")


if __name__ == "__main__":
    locale.setlocale(locale.LC_ALL, "en_US.UTF-8")
    for case in ("control", "other", "mixed"):
        with global_context(empty_globals()):
            run(case)

    with global_context(empty_globals()):
        run("mixed", incomplete="missing")
    with global_context(empty_globals()):
        run("mixed", incomplete="empty")
