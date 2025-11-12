from __future__ import annotations

import os
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Dict, List, Optional

from dateutil.relativedelta import relativedelta
from flask import (
    Flask,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from sqlalchemy import func

from models import Booking, Customer, Event, Expense, Payment, db


def create_app() -> Flask:
    app = Flask(__name__)
    app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv("DATABASE_URL", "sqlite:///eter.db")
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["SECRET_KEY"] = os.getenv("APP_SECRET_KEY", "super-secret-key")
    app.config["APP_USERNAME"] = os.getenv("APP_USERNAME", "admin")
    app.config["APP_PASSWORD"] = os.getenv("APP_PASSWORD", "eter1234")

    db.init_app(app)

    with app.app_context():
        db.create_all()
        seed_data()

    register_routes(app)

    return app


def login_required(view_func):
    from functools import wraps

    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if not session.get("user_authenticated"):
            return redirect(url_for("login", next=request.path))
        return view_func(*args, **kwargs)

    return wrapped


def register_routes(app: Flask) -> None:
    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "").strip()
            if (
                username == app.config["APP_USERNAME"]
                and password == app.config["APP_PASSWORD"]
            ):
                session["user_authenticated"] = True
                flash("Welcome back 👋", "success")
                next_url = request.args.get("next") or url_for("dashboard")
                return redirect(next_url)
            flash("Invalid credentials", "error")
        return render_template("login.html")

    @app.route("/logout")
    def logout():
        session.clear()
        flash("You have been signed out", "info")
        return redirect(url_for("login"))

    @app.route("/")
    @login_required
    def dashboard():
        now = datetime.now()
        today_start = datetime.combine(now.date(), datetime.min.time())
        week_start = today_start - timedelta(days=now.weekday())
        month_start = today_start.replace(day=1)

        summary_ranges = {
            "today": (today_start, today_start + timedelta(days=1)),
            "week": (week_start, week_start + timedelta(days=7)),
            "month": (month_start, (month_start + relativedelta(months=1))),
        }

        revenue_summary = {}
        expense_summary = {}
        net_summary = {}
        for key, (start, end) in summary_ranges.items():
            revenue = (
                db.session.query(func.coalesce(func.sum(Payment.amount), 0))
                .filter(Payment.date_time >= start, Payment.date_time < end)
                .scalar()
            )
            expenses = (
                db.session.query(func.coalesce(func.sum(Expense.amount), 0))
                .filter(Expense.date_time >= start, Expense.date_time < end)
                .scalar()
            )
            revenue_summary[key] = revenue
            expense_summary[key] = expenses
            net_summary[key] = Decimal(revenue) - Decimal(expenses)

        upcoming_events = (
            Event.query.filter(Event.date_time >= now)
            .order_by(Event.date_time.asc())
            .limit(5)
            .all()
        )
        upcoming_metrics = [event_metrics(event) for event in upcoming_events]

        top_customers = (
            db.session.query(Customer, func.coalesce(func.sum(Payment.amount), 0).label("lifetime"))
            .outerjoin(Payment)
            .group_by(Customer.id)
            .order_by(func.coalesce(func.sum(Payment.amount), 0).desc())
            .limit(5)
            .all()
        )

        return render_template(
            "dashboard.html",
            revenue_summary=revenue_summary,
            expense_summary=expense_summary,
            net_summary=net_summary,
            upcoming_metrics=upcoming_metrics,
            top_customers=top_customers,
        )

    @app.route("/events")
    @login_required
    def events_list():
        events = Event.query.order_by(Event.date_time.desc()).all()
        metrics = [event_metrics(event) for event in events]
        now_iso = datetime.now().strftime("%Y-%m-%dT%H:%M")
        return render_template("events/list.html", events_metrics=metrics, now_iso=now_iso)

    @app.route("/events/create", methods=["POST"])
    @login_required
    def create_event():
        form = request.form
        event = Event(
            name=form.get("name", "Untitled Event"),
            type=form.get("type", "Masterclass"),
            date_time=datetime.fromisoformat(form.get("date_time")),
            capacity=int(form.get("capacity", 0)),
            price_per_person=Decimal(form.get("price_per_person") or 0),
            base_cost_planned=Decimal(form.get("base_cost_planned") or 0),
            status=form.get("status", "Draft"),
        )
        event.theme_tags = parse_tags(form.get("theme_tags"))
        db.session.add(event)
        db.session.commit()
        flash("Event created", "success")
        return redirect(url_for("events_list"))

    @app.route("/events/<int:event_id>")
    @login_required
    def event_detail(event_id: int):
        event = Event.query.get_or_404(event_id)
        metrics = event_metrics(event)
        bookings = Booking.query.filter_by(event_id=event_id).order_by(Booking.created_at.desc()).all()
        payments = Payment.query.filter_by(event_id=event_id).order_by(Payment.date_time.desc()).all()
        expenses = Expense.query.filter_by(event_id=event_id).order_by(Expense.date_time.desc()).all()
        customers = Customer.query.order_by(Customer.full_name.asc()).all()
        current_time = datetime.now().strftime("%Y-%m-%dT%H:%M")
        return render_template(
            "events/detail.html",
            event=event,
            metrics=metrics,
            bookings=bookings,
            payments=payments,
            expenses=expenses,
            customers=customers,
            current_time=current_time,
        )

    @app.route("/bookings")
    @login_required
    def bookings_list():
        bookings = (
            Booking.query.order_by(Booking.created_at.desc())
            .join(Event)
            .add_entity(Event)
            .join(Customer)
            .add_entity(Customer)
            .all()
        )
        events = Event.query.order_by(Event.date_time.desc()).all()
        customers = Customer.query.order_by(Customer.full_name.asc()).all()
        return render_template(
            "bookings/list.html",
            bookings=bookings,
            events=events,
            customers=customers,
        )

    @app.route("/bookings/create", methods=["POST"])
    @login_required
    def create_booking():
        form = request.form
        event_id = int(form.get("event_id"))
        customer_id = form.get("customer_id")
        seats = int(form.get("seats", 1))
        price_per_seat = Decimal(form.get("price_per_seat") or 0)
        channel = form.get("channel")

        if customer_id:
            customer = Customer.query.get(int(customer_id))
        else:
            customer = create_or_update_customer_from_form(form)

        booking = Booking(
            event_id=event_id,
            customer=customer,
            seats=seats,
            price_per_seat=price_per_seat,
            status=form.get("status", "Reserved"),
            channel=channel,
        )
        db.session.add(booking)
        db.session.commit()
        flash("Booking saved", "success")
        return redirect(request.referrer or url_for("bookings_list"))

    @app.route("/bookings/<int:booking_id>/mark_paid", methods=["POST"])
    @login_required
    def mark_booking_paid(booking_id: int):
        booking = Booking.query.get_or_404(booking_id)
        amount_due = Decimal(booking.total_booking_amount)
        existing = booking_payment_total(booking)
        remaining = amount_due - existing
        if remaining <= 0:
            booking.status = "Paid"
            db.session.commit()
            flash("Booking already paid", "info")
            return redirect(request.referrer or url_for("bookings_list"))

        payment = Payment(
            event_id=booking.event_id,
            booking_id=booking.id,
            customer_id=booking.customer_id,
            amount=remaining,
            method=request.form.get("method", "Cash"),
            label="Ticket",
        )
        db.session.add(payment)
        db.session.flush()
        update_booking_payment_status(booking)
        db.session.commit()
        flash("Payment recorded and booking marked as paid", "success")
        return redirect(request.referrer or url_for("bookings_list"))

    @app.route("/payments/create", methods=["POST"])
    @login_required
    def create_payment():
        form = request.form
        booking_id = form.get("booking_id")
        event_id = form.get("event_id")
        customer_id = form.get("customer_id")

        payment = Payment(
            amount=Decimal(form.get("amount") or 0),
            method=form.get("method", "Cash"),
            label=form.get("label", "Ticket"),
            date_time=datetime.fromisoformat(form.get("date_time"))
            if form.get("date_time")
            else datetime.now(),
        )

        if booking_id:
            booking = Booking.query.get(int(booking_id))
            payment.booking = booking
            payment.event_id = booking.event_id
            payment.customer_id = booking.customer_id
        else:
            payment.event_id = int(event_id) if event_id else None
            payment.customer_id = int(customer_id) if customer_id else None

        db.session.add(payment)
        if payment.booking:
            update_booking_payment_status(payment.booking)
        db.session.commit()
        flash("Payment recorded", "success")
        return redirect(request.referrer or url_for("dashboard"))

    @app.route("/customers")
    @login_required
    def customers_list():
        tag_filter = request.args.get("tag")
        min_value = request.args.get("min_value")
        event_type = request.args.get("event_type")

        customers = Customer.query
        if tag_filter:
            customers = customers.filter(Customer.tags_tastes_raw.ilike(f"%{tag_filter}%"))

        customers = customers.order_by(Customer.full_name.asc()).all()

        customer_metrics = []
        for customer in customers:
            metrics = customer_overview(customer)
            if min_value and metrics["lifetime_value"] < Decimal(min_value):
                continue
            if event_type and event_type not in metrics["event_types"]:
                continue
            customer_metrics.append((customer, metrics))

        return render_template(
            "customers/list.html",
            customer_metrics=customer_metrics,
            tag_filter=tag_filter,
            min_value=min_value,
            event_type=event_type,
        )

    @app.route("/customers/create", methods=["POST"])
    @login_required
    def create_customer():
        customer = create_or_update_customer_from_form(request.form)
        db.session.add(customer)
        db.session.commit()
        flash("Customer saved", "success")
        return redirect(request.referrer or url_for("customers_list"))

    @app.route("/customers/<int:customer_id>")
    @login_required
    def customer_detail(customer_id: int):
        customer = Customer.query.get_or_404(customer_id)
        metrics = customer_overview(customer)
        related_bookings = (
            Booking.query.filter_by(customer_id=customer_id)
            .order_by(Booking.created_at.desc())
            .all()
        )
        payments = (
            Payment.query.filter_by(customer_id=customer_id)
            .order_by(Payment.date_time.desc())
            .all()
        )
        return render_template(
            "customers/detail.html",
            customer=customer,
            metrics=metrics,
            bookings=related_bookings,
            payments=payments,
        )

    @app.route("/expenses")
    @login_required
    def expenses_list():
        month = request.args.get("month")
        event_id = request.args.get("event_id")
        category = request.args.get("category")
        query = Expense.query.order_by(Expense.date_time.desc())

        if month:
            start = datetime.fromisoformat(f"{month}-01T00:00:00")
            end = start + relativedelta(months=1)
            query = query.filter(Expense.date_time >= start, Expense.date_time < end)
        if event_id:
            query = query.filter(Expense.event_id == int(event_id))
        if category:
            query = query.filter(Expense.category == category)

        expenses = query.all()
        total = sum(Decimal(exp.amount) for exp in expenses)
        capex_total = sum(Decimal(exp.amount) for exp in expenses if exp.is_capex)
        events = Event.query.order_by(Event.date_time.desc()).all()
        categories = sorted({exp.category for exp in Expense.query.all()})
        current_time = datetime.now().strftime("%Y-%m-%dT%H:%M")
        return render_template(
            "expenses/list.html",
            expenses=expenses,
            total=total,
            capex_total=capex_total,
            events=events,
            categories=categories,
            month=month,
            event_filter=event_id,
            category_filter=category,
            current_time=current_time,
        )

    @app.route("/expenses/create", methods=["POST"])
    @login_required
    def create_expense():
        form = request.form
        expense = Expense(
            date_time=datetime.fromisoformat(form.get("date_time")),
            category=form.get("category"),
            description=form.get("description"),
            amount=Decimal(form.get("amount") or 0),
            event_id=int(form.get("event_id")) if form.get("event_id") else None,
            paid_to=form.get("paid_to"),
            method=form.get("method", "Cash"),
            is_capex=bool(form.get("is_capex")),
            useful_life_months=int(form.get("useful_life_months"))
            if form.get("useful_life_months")
            else None,
            notes=form.get("notes"),
        )
        db.session.add(expense)
        db.session.commit()
        flash("Expense saved", "success")
        return redirect(request.referrer or url_for("expenses_list"))


def event_metrics(event: Event) -> Dict[str, Decimal]:
    revenue = (
        db.session.query(func.coalesce(func.sum(Payment.amount), 0))
        .filter(Payment.event_id == event.id)
        .scalar()
    )
    expenses = (
        db.session.query(func.coalesce(func.sum(Expense.amount), 0))
        .filter(Expense.event_id == event.id)
        .scalar()
    )
    seats_sold = (
        db.session.query(func.coalesce(func.sum(Booking.seats), 0))
        .filter(Booking.event_id == event.id)
        .scalar()
    )
    occupancy = Decimal(seats_sold) / event.capacity if event.capacity else Decimal(0)
    break_even = (
        Decimal(event.base_cost_planned or 0)
        / Decimal(event.price_per_person or 1)
        if event.price_per_person
        else Decimal(0)
    )
    profit = Decimal(revenue) - Decimal(expenses)
    margin = profit / Decimal(revenue) if revenue else Decimal(0)
    return {
        "event": event,
        "revenue": Decimal(revenue),
        "expenses": Decimal(expenses),
        "profit": profit,
        "margin": margin,
        "seats_sold": seats_sold,
        "occupancy": occupancy,
        "break_even": break_even,
    }


def booking_payment_total(booking: Booking) -> Decimal:
    total = (
        db.session.query(func.coalesce(func.sum(Payment.amount), 0))
        .filter(Payment.booking_id == booking.id)
        .scalar()
    )
    return Decimal(total)


def update_booking_payment_status(booking: Booking) -> None:
    total_paid = booking_payment_total(booking)
    amount_due = Decimal(booking.total_booking_amount)
    if total_paid >= amount_due and amount_due > 0:
        booking.status = "Paid"
    elif total_paid > 0:
        booking.status = "Pending"
    else:
        booking.status = "Reserved"


def parse_tags(raw: Optional[str]) -> List[str]:
    if not raw:
        return []
    return [tag.strip() for tag in raw.split(",") if tag.strip()]


def create_or_update_customer_from_form(form) -> Customer:
    customer_id = form.get("customer_id")
    if customer_id:
        customer = Customer.query.get(int(customer_id))
    else:
        customer = Customer()
    name = form.get("customer_full_name")
    if name:
        customer.full_name = name
    customer.email = form.get("customer_email") or customer.email
    customer.phone = form.get("customer_phone") or customer.phone
    customer.instagram_handle = form.get("customer_instagram") or customer.instagram_handle
    customer.source = form.get("customer_source") or customer.source
    tags = form.get("customer_tags")
    if tags:
        customer.tags_tastes = parse_tags(tags)
    notes = form.get("customer_notes")
    if notes:
        customer.notes = notes
    if not customer.full_name:
        customer.full_name = "Guest"
    db.session.add(customer)
    db.session.flush()
    return customer


def customer_overview(customer: Customer) -> Dict[str, Decimal]:
    payments_total = (
        db.session.query(func.coalesce(func.sum(Payment.amount), 0))
        .filter(Payment.customer_id == customer.id)
        .scalar()
    )
    events_attended = (
        db.session.query(func.count(func.distinct(Booking.event_id)))
        .filter(Booking.customer_id == customer.id)
        .scalar()
    )
    last_visit = (
        db.session.query(func.max(Event.date_time))
        .join(Booking, Booking.event_id == Event.id)
        .filter(Booking.customer_id == customer.id)
        .scalar()
    )
    event_types = (
        db.session.query(func.distinct(Event.type))
        .join(Booking, Booking.event_id == Event.id)
        .filter(Booking.customer_id == customer.id)
        .all()
    )
    avg_ticket = (Decimal(payments_total) / events_attended) if events_attended else Decimal(0)
    return {
        "lifetime_value": Decimal(payments_total),
        "events_attended": events_attended,
        "avg_ticket": avg_ticket,
        "last_visit": last_visit,
        "event_types": [row[0] for row in event_types],
    }


def seed_data() -> None:
    if Event.query.first():
        return

    # Customers
    alice = Customer(
        full_name="Alice Mendoza",
        email="alice@example.com",
        phone="555-1000",
        instagram_handle="@alicevino",
        source="IG",
        tags_tastes_raw="Natural wine, Jazz",
        notes="Prefers small group tastings."
    )
    ben = Customer(
        full_name="Ben Orozco",
        email="ben@example.com",
        phone="555-2000",
        instagram_handle="@benlistens",
        source="Friend",
        tags_tastes_raw="Listening bar, Japanese",
        notes="Loves vinyl nights."
    )

    # Events
    tasting = Event(
        name="Volcanic Wines Night",
        type="Tasting",
        date_time=datetime.now() + timedelta(days=3),
        capacity=20,
        price_per_person=Decimal("65"),
        base_cost_planned=Decimal("450"),
        status="On Sale",
        theme_tags_raw="Natural wine, Volcano"
    )
    masterclass = Event(
        name="Jazz & Sake Listening",
        type="Masterclass",
        date_time=datetime.now() + timedelta(days=14),
        capacity=25,
        price_per_person=Decimal("80"),
        base_cost_planned=Decimal("600"),
        status="Draft",
        theme_tags_raw="Sake, Jazz, Listening bar"
    )

    db.session.add_all([alice, ben, tasting, masterclass])
    db.session.flush()

    booking1 = Booking(
        event=tasting,
        customer=alice,
        seats=2,
        price_per_seat=Decimal("65"),
        status="Paid",
        channel="Instagram",
    )
    booking2 = Booking(
        event=tasting,
        customer=ben,
        seats=3,
        price_per_seat=Decimal("60"),
        status="Pending",
        channel="WhatsApp",
    )

    payment1 = Payment(
        event=tasting,
        booking=booking1,
        customer=alice,
        amount=Decimal("130"),
        method="BankTransfer",
        label="Ticket",
    )

    expense1 = Expense(
        event=tasting,
        category="Beverages",
        description="Volcanic wine selection",
        amount=Decimal("220"),
        paid_to="Terroir Imports",
        method="BankTransfer",
        is_capex=False,
    )
    expense2 = Expense(
        category="Gear",
        description="New vinyl turntable",
        amount=Decimal("800"),
        method="BankTransfer",
        is_capex=True,
        useful_life_months=24,
        notes="For listening sessions",
    )

    db.session.add_all([booking1, booking2, payment1, expense1, expense2])
    db.session.commit()


app = create_app()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
