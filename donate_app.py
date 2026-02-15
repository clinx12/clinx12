"""Console donation app with manual and automatic round-up donation options.

This module provides a small command-line program to track donations to charities,
including manual entries, recurring donations, and simulated open banking
round-up donations.
"""

from __future__ import annotations

import json
import math
import os
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Dict, List, Optional


STATE_FILE = "donation_state.json"
DEFAULT_CHARITIES = [
    "RSPCA Australia",
    "The Smith Family",
    "Beyond Blue",
]


@dataclass
class BankConnection:
    """Simple record for a simulated bank connection session."""

    provider: str
    account_id: str
    connected_at: str


class BankIntegration:
    """Simulates Australian open banking account linking and transaction retrieval.

    This class deliberately avoids any real network calls and provides placeholder
    methods that can later be replaced with concrete Basiq (or similar) API calls.
    """

    def __init__(self, provider_name: str = "Basiq") -> None:
        self.provider_name = provider_name
        self.connection: Optional[BankConnection] = None

    def connect_account(self, api_key: str) -> BankConnection:
        """Simulate linking a bank account.

        Args:
            api_key: API key used to authenticate with a provider. In this simulated
                version it is only validated for non-empty input.

        Returns:
            A BankConnection object representing the linked account.
        """
        if not api_key.strip():
            raise ValueError("An API key is required to connect a bank account.")

        # Placeholder for: create user / consent / institution link via provider SDK.
        self.connection = BankConnection(
            provider=self.provider_name,
            account_id=f"acc_{uuid.uuid4().hex[:10]}",
            connected_at=datetime.utcnow().isoformat(),
        )
        return self.connection

    def fetch_recent_transactions(self) -> List[Dict[str, object]]:
        """Return a simulated set of recent transactions.

        Returns:
            List of transaction dictionaries with amount values suitable for
            round-up calculations.
        """
        if not self.connection:
            raise RuntimeError("No bank account connected.")

        # Placeholder for a provider transaction endpoint response payload.
        now = datetime.utcnow()
        sample_amounts = [12.30, 4.99, 27.45, 8.01, 55.70]
        transactions: List[Dict[str, object]] = []
        for index, amount in enumerate(sample_amounts, start=1):
            transactions.append(
                {
                    "id": f"txn_{uuid.uuid4().hex[:10]}",
                    "date": (now - timedelta(days=index)).strftime("%Y-%m-%d"),
                    "description": f"Card purchase #{index}",
                    "amount": amount,
                }
            )
        return transactions

    @staticmethod
    def calculate_roundups(transactions: List[Dict[str, object]]) -> List[Dict[str, object]]:
        """Calculate round-up amounts using ceil logic for positive spend values.

        Each eligible transaction contributes ``ceil(amount) - amount``. Exact-dollar
        values yield a zero round-up and are excluded.
        """
        roundup_entries: List[Dict[str, object]] = []
        for transaction in transactions:
            amount = float(transaction.get("amount", 0.0))
            if amount <= 0:
                # Ignore incoming credits or empty values.
                continue

            roundup = round(math.ceil(amount) - amount, 2)
            if roundup <= 0:
                continue

            roundup_entries.append(
                {
                    "transaction_id": transaction["id"],
                    "description": transaction.get("description", ""),
                    "amount": amount,
                    "roundup": roundup,
                }
            )
        return roundup_entries


class DonationApp:
    """Stateful console app for managing charity donations."""

    def __init__(self, state_file: str = STATE_FILE) -> None:
        self.state_file = state_file
        self.state = self._load_state()
        self.bank_integration = BankIntegration(self.state["bank"]["provider"])

        # Rehydrate a previous simulated connection so fetch works across runs.
        if self.state["bank"].get("connected") and self.state["bank"].get("account_id"):
            self.bank_integration.connection = BankConnection(
                provider=self.state["bank"]["provider"],
                account_id=self.state["bank"]["account_id"],
                connected_at=self.state["bank"].get("connected_at", ""),
            )

    def _default_state(self) -> Dict[str, object]:
        charities = {name: 0.0 for name in DEFAULT_CHARITIES}
        return {
            "charities": charities,
            "selected_charity": DEFAULT_CHARITIES[0],
            "manual_entries": [],
            "recurring": {
                "enabled": False,
                "amount": 0.0,
                "interval_days": 30,
                "last_applied": None,
            },
            "donation_pool": 0.0,
            "bank": {
                "provider": "Basiq",
                "connected": False,
                "account_id": None,
                "connected_at": None,
                "transactions": [],
                "roundups_applied_ids": [],
            },
        }

    def _load_state(self) -> Dict[str, object]:
        if not os.path.exists(self.state_file):
            return self._default_state()
        with open(self.state_file, "r", encoding="utf-8") as file:
            return json.load(file)

    def _save_state(self) -> None:
        with open(self.state_file, "w", encoding="utf-8") as file:
            json.dump(self.state, file, indent=2)

    def _allocate_to_selected_charity(self, amount: float, source: str) -> None:
        charity = self.state["selected_charity"]
        self.state["charities"][charity] = round(self.state["charities"][charity] + amount, 2)
        self.state["donation_pool"] = round(self.state["donation_pool"] + amount, 2)
        print(f"Added ${amount:.2f} from {source} to {charity}.")

    def process_due_recurring(self) -> None:
        recurring = self.state["recurring"]
        if not recurring["enabled"]:
            return

        today = datetime.utcnow().date()
        last_applied = recurring["last_applied"]

        if last_applied:
            last_date = datetime.fromisoformat(last_applied).date()
            if today < last_date + timedelta(days=int(recurring["interval_days"])):
                return

        amount = float(recurring["amount"])
        if amount > 0:
            self._allocate_to_selected_charity(amount, "recurring donation")
            recurring["last_applied"] = datetime.utcnow().isoformat()
            self._save_state()

    def add_manual_donation(self) -> None:
        amount_text = input("Enter manual donation amount: $").strip()
        try:
            amount = round(float(amount_text), 2)
        except ValueError:
            print("Invalid amount.")
            return

        if amount <= 0:
            print("Amount must be positive.")
            return

        self.state["manual_entries"].append(
            {
                "amount": amount,
                "charity": self.state["selected_charity"],
                "timestamp": datetime.utcnow().isoformat(),
            }
        )
        self._allocate_to_selected_charity(amount, "manual entry")
        self._save_state()

    def choose_charity(self) -> None:
        names = list(self.state["charities"].keys())
        print("Available charities:")
        for idx, name in enumerate(names, start=1):
            print(f"  {idx}. {name}")

        choice = input("Select charity number: ").strip()
        if not choice.isdigit() or not (1 <= int(choice) <= len(names)):
            print("Invalid choice.")
            return

        self.state["selected_charity"] = names[int(choice) - 1]
        self._save_state()
        print(f"Selected charity: {self.state['selected_charity']}")

    def configure_recurring(self) -> None:
        enabled = input("Enable recurring donations? (y/n): ").strip().lower() == "y"
        self.state["recurring"]["enabled"] = enabled
        if not enabled:
            self._save_state()
            print("Recurring donations disabled.")
            return

        try:
            amount = float(input("Recurring amount: $").strip())
            interval_days = int(input("Recurring interval in days (e.g. 30): ").strip())
        except ValueError:
            print("Invalid recurring donation settings.")
            return

        if amount <= 0 or interval_days <= 0:
            print("Amount and interval must be positive.")
            return

        self.state["recurring"]["amount"] = round(amount, 2)
        self.state["recurring"]["interval_days"] = interval_days
        self.state["recurring"]["last_applied"] = None
        self._save_state()
        print("Recurring donations configured.")

    def connect_bank_account(self) -> None:
        api_key = os.getenv("BASIQ_API_KEY")
        if not api_key:
            api_key = input("Enter Basiq API key (simulated): ").strip()

        try:
            connection = self.bank_integration.connect_account(api_key)
        except ValueError as error:
            print(error)
            return

        self.state["bank"]["provider"] = connection.provider
        self.state["bank"]["connected"] = True
        self.state["bank"]["account_id"] = connection.account_id
        self.state["bank"]["connected_at"] = connection.connected_at
        self._save_state()
        print(f"Connected bank account {connection.account_id} via {connection.provider}.")

    def fetch_bank_transactions(self) -> None:
        try:
            transactions = self.bank_integration.fetch_recent_transactions()
        except RuntimeError as error:
            print(error)
            return

        self.state["bank"]["transactions"] = transactions
        self._save_state()

        print(f"Fetched {len(transactions)} transactions.")
        for transaction in transactions:
            print(
                f"- {transaction['date']}: {transaction['description']} "
                f"${float(transaction['amount']):.2f}"
            )

    def apply_automatic_roundups(self) -> None:
        transactions = self.state["bank"].get("transactions", [])
        if not transactions:
            print("No bank transactions available. Fetch transactions first.")
            return

        applied_ids = set(self.state["bank"].get("roundups_applied_ids", []))
        roundup_entries = self.bank_integration.calculate_roundups(transactions)
        new_entries = [entry for entry in roundup_entries if entry["transaction_id"] not in applied_ids]

        if not new_entries:
            print("No new round-ups to apply.")
            return

        total_roundup = 0.0
        for entry in new_entries:
            total_roundup += float(entry["roundup"])
            applied_ids.add(entry["transaction_id"])
            print(
                f"Round-up from {entry['description']}: "
                f"${entry['roundup']:.2f} (txn ${entry['amount']:.2f})"
            )

        total_roundup = round(total_roundup, 2)
        self._allocate_to_selected_charity(total_roundup, "automatic bank round-ups")
        self.state["bank"]["roundups_applied_ids"] = sorted(applied_ids)
        self._save_state()

    def show_report(self) -> None:
        print("\nDonation Report")
        print("-" * 40)
        print(f"Selected charity: {self.state['selected_charity']}")
        print(f"Donation pool total: ${self.state['donation_pool']:.2f}")
        print("Charity allocations:")
        for charity, amount in self.state["charities"].items():
            print(f"  - {charity}: ${amount:.2f}")

        recurring = self.state["recurring"]
        if recurring["enabled"]:
            print(
                "Recurring: enabled "
                f"(${recurring['amount']:.2f} every {recurring['interval_days']} days)"
            )
        else:
            print("Recurring: disabled")

        bank = self.state["bank"]
        status = "connected" if bank["connected"] else "not connected"
        print(f"Bank integration ({bank['provider']}): {status}")
        print(f"Stored transactions: {len(bank.get('transactions', []))}")

    def run(self) -> None:
        """Run the interactive console menu."""
        while True:
            self.process_due_recurring()
            print("\nDonation App Menu")
            print("1. Add manual donation")
            print("2. Select charity")
            print("3. Configure recurring donation")
            print("4. Show report")
            print("5. Connect bank account")
            print("6. Fetch bank transactions")
            print("7. Apply automatic round-ups")
            print("8. Exit")

            choice = input("Choose an option: ").strip()
            if choice == "1":
                self.add_manual_donation()
            elif choice == "2":
                self.choose_charity()
            elif choice == "3":
                self.configure_recurring()
            elif choice == "4":
                self.show_report()
            elif choice == "5":
                self.connect_bank_account()
            elif choice == "6":
                self.fetch_bank_transactions()
            elif choice == "7":
                self.apply_automatic_roundups()
            elif choice == "8":
                self._save_state()
                print("Goodbye!")
                return
            else:
                print("Invalid option. Please choose again.")


if __name__ == "__main__":
    DonationApp().run()
