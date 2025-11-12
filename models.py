from __future__ import annotations

from datetime import datetime
from typing import List

from flask_sqlalchemy import SQLAlchemy


db = SQLAlchemy()


def current_timestamp() -> datetime:
    return datetime.utcnow()


class Customer(db.Model):
    __tablename__ = "customers"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120))
    phone = db.Column(db.String(50))
    instagram_handle = db.Column(db.String(120))
    source = db.Column(db.String(50))
    tags_tastes_raw = db.Column("tags_tastes", db.Text, default="")
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=current_timestamp, nullable=False)

    bookings = db.relationship("Booking", back_populates="customer", cascade="all, delete-orphan")
    payments = db.relationship("Payment", back_populates="customer", cascade="all, delete-orphan")

    @property
    def tags_tastes(self) -> List[str]:
        if not self.tags_tastes_raw:
            return []
        return [tag.strip() for tag in self.tags_tastes_raw.split(",") if tag.strip()]

    @tags_tastes.setter
    def tags_tastes(self, value: List[str]) -> None:
        self.tags_tastes_raw = ", ".join(sorted({tag.strip() for tag in value if tag.strip()}))


class Event(db.Model):
    __tablename__ = "events"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    type = db.Column(db.String(50), nullable=False)
    date_time = db.Column(db.DateTime, nullable=False)
    capacity = db.Column(db.Integer, nullable=False)
    price_per_person = db.Column(db.Numeric(10, 2), nullable=False)
    base_cost_planned = db.Column(db.Numeric(10, 2), default=0)
    status = db.Column(db.String(20), default="Draft", nullable=False)
    theme_tags_raw = db.Column("theme_tags", db.Text, default="")

    bookings = db.relationship("Booking", back_populates="event", cascade="all, delete-orphan")
    payments = db.relationship("Payment", back_populates="event", cascade="all, delete-orphan")
    expenses = db.relationship("Expense", back_populates="event", cascade="all, delete-orphan")

    @property
    def theme_tags(self) -> List[str]:
        if not self.theme_tags_raw:
            return []
        return [tag.strip() for tag in self.theme_tags_raw.split(",") if tag.strip()]

    @theme_tags.setter
    def theme_tags(self, value: List[str]) -> None:
        self.theme_tags_raw = ", ".join(sorted({tag.strip() for tag in value if tag.strip()}))


class Booking(db.Model):
    __tablename__ = "bookings"

    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(db.Integer, db.ForeignKey("events.id"), nullable=False)
    customer_id = db.Column(db.Integer, db.ForeignKey("customers.id"), nullable=False)
    seats = db.Column(db.Integer, nullable=False)
    price_per_seat = db.Column(db.Numeric(10, 2), nullable=False)
    status = db.Column(db.String(20), nullable=False, default="Reserved")
    channel = db.Column(db.String(50))
    created_at = db.Column(db.DateTime, default=current_timestamp, nullable=False)

    event = db.relationship("Event", back_populates="bookings")
    customer = db.relationship("Customer", back_populates="bookings")
    payments = db.relationship("Payment", back_populates="booking")

    @property
    def total_booking_amount(self):
        return (self.seats or 0) * (self.price_per_seat or 0)


class Payment(db.Model):
    __tablename__ = "payments"

    id = db.Column(db.Integer, primary_key=True)
    date_time = db.Column(db.DateTime, default=current_timestamp, nullable=False)
    event_id = db.Column(db.Integer, db.ForeignKey("events.id"))
    booking_id = db.Column(db.Integer, db.ForeignKey("bookings.id"))
    customer_id = db.Column(db.Integer, db.ForeignKey("customers.id"))
    amount = db.Column(db.Numeric(10, 2), nullable=False)
    method = db.Column(db.String(20), nullable=False)
    label = db.Column(db.String(50), nullable=False, default="Ticket")

    event = db.relationship("Event", back_populates="payments")
    booking = db.relationship("Booking", back_populates="payments")
    customer = db.relationship("Customer", back_populates="payments")


class Expense(db.Model):
    __tablename__ = "expenses"

    id = db.Column(db.Integer, primary_key=True)
    date_time = db.Column(db.DateTime, default=current_timestamp, nullable=False)
    category = db.Column(db.String(50), nullable=False)
    description = db.Column(db.String(255), nullable=False)
    amount = db.Column(db.Numeric(10, 2), nullable=False)
    event_id = db.Column(db.Integer, db.ForeignKey("events.id"))
    paid_to = db.Column(db.String(120))
    method = db.Column(db.String(20), nullable=False)
    is_capex = db.Column(db.Boolean, default=False)
    useful_life_months = db.Column(db.Integer)
    notes = db.Column(db.Text)

    event = db.relationship("Event", back_populates="expenses")

    @property
    def monthly_allocation(self):
        if self.is_capex and self.useful_life_months and self.useful_life_months > 0:
            return float(self.amount) / float(self.useful_life_months)
        return None
