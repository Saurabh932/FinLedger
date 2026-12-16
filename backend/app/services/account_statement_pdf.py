from datetime import date
from decimal import Decimal
from html import escape
from io import BytesIO
from typing import Any, TypedDict

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.models.account import Account


class AccountStatementRow(TypedDict):
    date: str
    reference: str
    type: str
    description: str
    debit: Decimal
    credit: Decimal
    balance: Decimal


def _paragraph(value: object, style) -> Paragraph:
    return Paragraph(escape(str(value)), style)


def _money(value: Decimal) -> str:
    return f"{value:,.2f}"


def build_account_statement_pdf(
    *,
    account: Account,
    date_from: date | None,
    date_to: date | None,
    opening_balance: Decimal,
    closing_balance: Decimal,
    rows: list[AccountStatementRow],
) -> bytes:
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        rightMargin=14 * mm,
        leftMargin=14 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title=f"Account statement {account.account_number}",
    )
    styles = getSampleStyleSheet()
    body = styles["BodyText"]
    story = [
        Paragraph("FinLedger account statement", styles["Title"]),
        Spacer(1, 5 * mm),
        Paragraph(
            f"Account: {escape(account.account_name or account.account_type)}",
            body,
        ),
        Paragraph(
            f"Number: {escape(account.account_number)} | "
            f"Status: {escape(account.status)} | "
            f"Currency: {escape(account.currency)}",
            body,
        ),
        Paragraph(
            f"Period: {date_from.isoformat() if date_from else 'Account opening'} "
            f"to {date_to.isoformat() if date_to else 'Current'}",
            body,
        ),
        Paragraph(
            f"Opening balance: {account.currency} {_money(opening_balance)}"
            f" | Closing balance: {account.currency} {_money(closing_balance)}",
            body,
        ),
        Spacer(1, 5 * mm),
    ]

    table_data: list[list[Any]] = [
        [
            "Date",
            "Reference",
            "Type",
            "Description",
            "Debit",
            "Credit",
            "Balance",
        ]
    ]
    for row in rows:
        table_data.append(
            [
                _paragraph(row["date"], body),
                _paragraph(row["reference"], body),
                _paragraph(row["type"], body),
                _paragraph(row["description"], body),
                _money(row["debit"]),
                _money(row["credit"]),
                _money(row["balance"]),
            ]
        )

    table = Table(
        table_data,
        colWidths=[30 * mm, 38 * mm, 24 * mm, 70 * mm, 25 * mm, 25 * mm, 28 * mm],
        repeatRows=1,
        splitByRow=1,
    )
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#252525")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#D8D5D0")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ALIGN", (4, 1), (-1, -1), "RIGHT"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(table)
    document.build(story)
    return buffer.getvalue()
