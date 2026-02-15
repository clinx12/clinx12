#!/usr/bin/env python3
"""Console charity donation app with round-ups and recurring contributions."""

from __future__ import annotations

import json
import math
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

DATA_FILE = Path("donate_app_data.json")
DEFAULT_CHARITIES = ["Education", "Health", "Environment", "Animal Welfare"]


class DonateApp:
    def __init__(self, data_file: Path = DATA_FILE) -> None:
        self.data_file = data_file
        self.data = self._load_data()

    def _default_data(self) -> Dict[str, Any]:
        return {
            "selected_charity": DEFAULT_CHARITIES[0],
            "transactions": [],
            "donation_history": [],
            "donations_by_charity": {},
            "recurring_donations": [],
        }

    def _load_data(self) -> Dict[str, Any]:
        if not self.data_file.exists():
            return self._default_data()
        try:
            with self.data_file.open("r", encoding="utf-8") as f:
                data = json.load(f)
        except (json.JSONDecodeError, OSError):
            print("Warning: Could not load saved data. Starting with a fresh profile.")
            return self._default_data()

        defaults = self._default_data()
        for key, value in defaults.items():
            data.setdefault(key, value)
        return data

    def save_data(self) -> None:
        with self.data_file.open("w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=2)

    @staticmethod
    def _now_iso() -> str:
        return datetime.now().isoformat(timespec="seconds")

    @staticmethod
    def _to_float(value: str) -> Optional[float]:
        try:
            number = float(value)
            if number < 0:
                return None
            return number
        except ValueError:
            return None

    def _record_donation(self, amount: float, charity: str, donation_type: str, details: str = "") -> None:
        self.data["donations_by_charity"][charity] = round(
            self.data["donations_by_charity"].get(charity, 0.0) + amount,
            2,
        )
        self.data["donation_history"].append(
            {
                "timestamp": self._now_iso(),
                "type": donation_type,
                "amount": round(amount, 2),
                "charity": charity,
                "details": details,
            }
        )

    def process_transactions(self, transactions: List[float]) -> None:
        charity = self.data["selected_charity"]
        round_up_total = 0.0

        for amount in transactions:
            if amount <= 0:
                continue
            rounded = math.ceil(amount)
            round_up = round(rounded - amount, 2)
            self.data["transactions"].append(
                {
                    "timestamp": self._now_iso(),
                    "amount": round(amount, 2),
                    "rounded_to": rounded,
                    "round_up": round_up,
                    "charity": charity,
                }
            )
            if round_up > 0:
                self._record_donation(
                    amount=round_up,
                    charity=charity,
                    donation_type="round_up",
                    details=f"Round-up from transaction ${amount:.2f}",
                )
                round_up_total += round_up

        self.save_data()
        print(
            f"Processed {len(transactions)} transactions. "
            f"Round-up donated to {charity}: ${round(round_up_total, 2):.2f}"
        )

    def enter_transactions_manually(self) -> None:
        print("Enter transaction amounts separated by commas (example: 3.50, 7.20, 12):")
        raw = input("> ").strip()
        if not raw:
            print("No transactions entered.")
            return

        parsed: List[float] = []
        for part in raw.split(","):
            amount = self._to_float(part.strip())
            if amount is None:
                print(f"Skipping invalid amount: {part.strip()}")
                continue
            parsed.append(amount)

        if not parsed:
            print("No valid transactions to process.")
            return
        self.process_transactions(parsed)

    def load_transactions_from_file(self) -> None:
        path = Path(input("Enter file path for transactions: ").strip())
        if not path.exists():
            print("File not found.")
            return

        try:
            content = path.read_text(encoding="utf-8")
        except OSError:
            print("Unable to read file.")
            return

        transactions: List[float] = []
        if path.suffix.lower() == ".json":
            try:
                values = json.loads(content)
                if isinstance(values, list):
                    for item in values:
                        amount = self._to_float(str(item))
                        if amount is not None:
                            transactions.append(amount)
                else:
                    print("JSON file must contain a list of numbers.")
                    return
            except json.JSONDecodeError:
                print("Invalid JSON file.")
                return
        else:
            for token in content.replace("\n", ",").split(","):
                token = token.strip()
                if not token:
                    continue
                amount = self._to_float(token)
                if amount is not None:
                    transactions.append(amount)

        if not transactions:
            print("No valid transactions found in file.")
            return
        self.process_transactions(transactions)

    def choose_charity(self) -> None:
        print("\nChoose a charity/cause:")
        for i, charity in enumerate(DEFAULT_CHARITIES, start=1):
            print(f"{i}. {charity}")
        print(f"{len(DEFAULT_CHARITIES) + 1}. Enter custom charity")

        choice = input("Select option: ").strip()
        if not choice.isdigit():
            print("Invalid selection.")
            return

        selected = int(choice)
        if 1 <= selected <= len(DEFAULT_CHARITIES):
            self.data["selected_charity"] = DEFAULT_CHARITIES[selected - 1]
        elif selected == len(DEFAULT_CHARITIES) + 1:
            custom = input("Enter custom charity name: ").strip()
            if not custom:
                print("Charity name cannot be blank.")
                return
            self.data["selected_charity"] = custom
        else:
            print("Invalid selection.")
            return

        self.save_data()
        print(f"Selected charity: {self.data['selected_charity']}")

    def _add_month(self, d: date) -> date:
        year = d.year + (d.month // 12)
        month = (d.month % 12) + 1
        day = min(d.day, 28)
        return date(year, month, day)

    def _next_due_date(self, start: date, frequency: str) -> date:
        if frequency == "daily":
            return start + timedelta(days=1)
        if frequency == "weekly":
            return start + timedelta(days=7)
        return self._add_month(start)

    def _count_due(self, last_processed: date, frequency: str, today: date) -> int:
        due_count = 0
        cursor = last_processed
        while True:
            nxt = self._next_due_date(cursor, frequency)
            if nxt > today:
                break
            due_count += 1
            cursor = nxt
        return due_count

    def setup_recurring_donation(self) -> None:
        amount = self._to_float(input("Recurring donation amount: $").strip())
        if amount is None or amount == 0:
            print("Please enter a valid amount greater than 0.")
            return

        print("Frequency options: daily, weekly, monthly")
        frequency = input("Choose frequency: ").strip().lower()
        if frequency not in {"daily", "weekly", "monthly"}:
            print("Invalid frequency.")
            return

        charity = input(
            f"Charity for recurring donation (Enter for current: {self.data['selected_charity']}): "
        ).strip()
        if not charity:
            charity = self.data["selected_charity"]

        recurring = {
            "id": len(self.data["recurring_donations"]) + 1,
            "amount": round(amount, 2),
            "frequency": frequency,
            "charity": charity,
            "last_processed_date": date.today().isoformat(),
        }
        self.data["recurring_donations"].append(recurring)
        self.save_data()
        print(f"Recurring donation #{recurring['id']} created.")

    def make_one_off_donation(self) -> None:
        amount = self._to_float(input("One-off donation amount: $").strip())
        if amount is None or amount == 0:
            print("Please enter a valid amount greater than 0.")
            return

        charity = input(
            f"Charity for one-off donation (Enter for current: {self.data['selected_charity']}): "
        ).strip()
        if not charity:
            charity = self.data["selected_charity"]

        self._record_donation(amount, charity, "one_off", "One-off lump-sum donation")
        self.save_data()
        print(f"Donated ${amount:.2f} to {charity}.")

    def process_recurring_donations(self) -> None:
        if not self.data["recurring_donations"]:
            print("No recurring donations configured.")
            return

        today = date.today()
        total_processed = 0.0

        for recurring in self.data["recurring_donations"]:
            try:
                last_date = date.fromisoformat(recurring["last_processed_date"])
            except ValueError:
                last_date = today

            due_count = self._count_due(last_date, recurring["frequency"], today)
            if due_count <= 0:
                continue

            donation_amount = round(recurring["amount"] * due_count, 2)
            total_processed += donation_amount
            self._record_donation(
                amount=donation_amount,
                charity=recurring["charity"],
                donation_type="recurring",
                details=f"{due_count} x {recurring['frequency']} recurring donation(s)",
            )

            cursor = last_date
            for _ in range(due_count):
                cursor = self._next_due_date(cursor, recurring["frequency"])
            recurring["last_processed_date"] = cursor.isoformat()

        self.save_data()
        if total_processed > 0:
            print(f"Processed recurring donations: ${total_processed:.2f}")
        else:
            print("No recurring donations due today.")

    def show_donation_history(self) -> None:
        donations_by_charity = self.data["donations_by_charity"]
        total = round(sum(donations_by_charity.values()), 2)

        print("\n=== Donation Totals by Charity ===")
        if not donations_by_charity:
            print("No donations yet.")
        else:
            for charity, amount in sorted(donations_by_charity.items()):
                print(f"- {charity}: ${amount:.2f}")
        print(f"Total Donated: ${total:.2f}")

        print("\n=== Recent Donation History (Last 10) ===")
        history = self.data["donation_history"][-10:]
        if not history:
            print("No donation history available.")
            return
        for entry in history:
            print(
                f"[{entry['timestamp']}] ${entry['amount']:.2f} to {entry['charity']} "
                f"({entry['type']}) - {entry.get('details', '')}"
            )

    def show_menu(self) -> None:
        print("\n=== Donate App ===")
        print(f"Current selected charity: {self.data['selected_charity']}")
        print("1. Load transactions from file")
        print("2. Enter transactions manually")
        print("3. Choose charity/cause")
        print("4. Set up recurring donation")
        print("5. Make one-off donation")
        print("6. Process due recurring donations")
        print("7. View donation history")
        print("8. Exit")

    def run(self) -> None:
        self.process_recurring_donations()
        while True:
            self.show_menu()
            choice = input("Select an option: ").strip()

            if choice == "1":
                self.load_transactions_from_file()
            elif choice == "2":
                self.enter_transactions_manually()
            elif choice == "3":
                self.choose_charity()
            elif choice == "4":
                self.setup_recurring_donation()
            elif choice == "5":
                self.make_one_off_donation()
            elif choice == "6":
                self.process_recurring_donations()
            elif choice == "7":
                self.show_donation_history()
            elif choice == "8":
                self.save_data()
                print("Goodbye! Keep making a positive impact.")
                break
            else:
                print("Invalid option. Please choose from 1-8.")


def main() -> None:
    app = DonateApp()
    app.run()


if __name__ == "__main__":
    main()
