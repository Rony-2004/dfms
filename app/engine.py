"""Payment allocation engine (pure logic, no database).

Rules carried over unchanged from the original DFMS_PRO PaymentEngine:
* only whole monthly fees are accepted (no partial payments);
* the first new month of a payment is ALLOCATED, further new months are ADVANCE;
* paying a month that was covered in advance converts it to ALLOCATED and
  rolls the advance horizon forward by the same number of months.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from datetime import date
from typing import Callable, Iterable, Optional

@dataclass(frozen=True)
class Period:
    year: int
    month: int
    def next(self):
        return Period(self.year + 1, 1) if self.month == 12 else Period(self.year, self.month + 1)
    def key(self):
        return self.year * 100 + self.month
    def label(self):
        return date(self.year, self.month, 1).strftime("%b-%Y")

@dataclass(frozen=True)
class ExistingAllocation:
    year: int
    month: int
    monthly_fee: int
    status: str
    collection_id: Optional[int] = None
    @property
    def period(self):
        return Period(self.year, self.month)

@dataclass(frozen=True)
class AllocationPlan:
    year: int
    month: int
    monthly_fee: int
    amount: int
    status: str
    action: str
    previous_collection_id: Optional[int] = None
    @property
    def period(self):
        return Period(self.year, self.month)
    @property
    def label(self):
        return self.period.label()

@dataclass(frozen=True)
class PaymentPlan:
    member_id: int
    amount_received: int
    total_allocated: int
    remaining: int
    allocations: tuple[AllocationPlan, ...] = field(default_factory=tuple)
    @property
    def is_valid(self):
        return self.amount_received > 0 and self.remaining == 0 and self.total_allocated == self.amount_received

class PaymentEngineError(ValueError):
    pass

class PaymentEngine:
    VALID_STATUSES={"ALLOCATED","ADVANCE","REVERSED"}

    def __init__(self, member_id:int, current_period:Period,
                 fee_provider:Callable[[Period],int],
                 existing_allocations:Iterable[ExistingAllocation]=()):
        self.member_id=int(member_id)
        self.current_period=current_period
        self.fee_provider=fee_provider
        self.existing={a.period.key():a for a in existing_allocations if a.status in self.VALID_STATUSES}

    def applicable_fee(self, period):
        fee=int(self.fee_provider(period))
        if fee<=0:
            raise PaymentEngineError(f"Invalid monthly fee for {period.label()}: ₹{fee}")
        return fee

    def build_plan(self, amount_received:int):
        amount=int(amount_received)
        if amount<=0:
            raise PaymentEngineError("Payment amount must be greater than zero.")

        remaining=amount
        actuals=[]
        converted_advances=[]
        period=self.current_period
        safety=0

        # Consume complete monthly obligations from the earliest period.
        while remaining>0:
            safety+=1
            if safety>240:
                raise PaymentEngineError("Payment allocation exceeded the 20-year safety limit.")

            existing=self.existing.get(period.key())

            if existing and existing.status=="ALLOCATED":
                period=period.next()
                continue

            fee=self.applicable_fee(period)

            if remaining < fee:
                break

            if existing and existing.status=="ADVANCE":
                converted_advances.append(
                    AllocationPlan(
                        period.year, period.month, fee, fee,
                        "ALLOCATED", "CONVERT_ADVANCE_TO_ACTUAL",
                        existing.collection_id
                    )
                )
            else:
                actuals.append(
                    AllocationPlan(
                        period.year, period.month, fee, fee,
                        "ALLOCATED", "CREATE_ACTUAL"
                    )
                )

            remaining-=fee
            period=period.next()

        if remaining:
            raise PaymentEngineError(
                "Partial payment is not allowed. "
                f"₹{amount} cannot be allocated into complete monthly fees. "
                f"Unallocated amount: ₹{remaining}."
            )

        # Preserve the existing advance horizon by rolling every converted
        # advance forward by one complete month. This is the critical rule:
        # Jul ₹900 => Jul actual, Aug advance, Sep advance.
        # Aug ₹300 => Aug actual, Sep remains covered, Oct becomes advance.
        #
        # If several existing advance months are converted by one payment,
        # the same number of new advance months are appended after the
        # current last covered period.
        # Roll past everything already covered AND every new month this payment
        # adds, otherwise a rolled advance can land on a month we just paid
        # (bug in the original engine: duplicate month -> save failed).
        last_covered = self._last_covered_period()
        for item in actuals:
            if last_covered is None or item.period.key() > last_covered.key():
                last_covered = item.period
        rolled_advances=[]

        if converted_advances:
            roll_period = last_covered.next() if last_covered else period
            for _ in converted_advances:
                fee=self.applicable_fee(roll_period)
                rolled_advances.append(
                    AllocationPlan(
                        roll_period.year, roll_period.month, fee, fee,
                        "ADVANCE", "CREATE_ROLLED_ADVANCE"
                    )
                )
                roll_period=roll_period.next()

        # Any brand-new months paid beyond the previous coverage horizon
        # become ADVANCE, except the first actual month of this payment.
        new_actuals=actuals
        if new_actuals:
            # actuals already represent months that were not previously covered.
            # Only the first new actual is current payment; subsequent new
            # months are advance-covered.
            first= new_actuals[0]
            normalized=[first]
            for item in new_actuals[1:]:
                normalized.append(
                    AllocationPlan(
                        item.year,item.month,item.monthly_fee,item.amount,
                        "ADVANCE","CREATE_ADVANCE"
                    )
                )
        else:
            normalized=[]

        plan_items=normalized + converted_advances + rolled_advances

        return PaymentPlan(
            self.member_id, amount,
            sum(x.amount for x in plan_items if x.action!="CREATE_ROLLED_ADVANCE"),
            0,
            tuple(plan_items)
        )

    def _last_covered_period(self):
        covered=[a.period for a in self.existing.values() if a.status in ("ALLOCATED","ADVANCE")]
        return max(covered, key=lambda p:p.key()) if covered else None

def make_period(year,month):
    if not 1<=int(month)<=12: raise ValueError("Month must be between 1 and 12.")
    return Period(int(year),int(month))
