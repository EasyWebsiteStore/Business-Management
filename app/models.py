from datetime import datetime
from decimal import Decimal
from typing import Optional

from . import db


class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    category = db.Column(db.String(50), nullable=False)  # Ice, Green, Gear
    cost_price = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    sale_price = db.Column(db.Numeric(10, 2), nullable=False, default=0)

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Product {self.name}>"


class CustomerGroup(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), unique=True, nullable=False)
    customers = db.relationship('Customer', back_populates='group')

    def __repr__(self) -> str:  # pragma: no cover
        return f"<CustomerGroup {self.name}>"


class Customer(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), nullable=True)
    phone = db.Column(db.String(40), nullable=True)

    group_id = db.Column(db.Integer, db.ForeignKey('customer_group.id'), nullable=True)
    group = db.relationship('CustomerGroup', back_populates='customers')

    sales = db.relationship('Sale', back_populates='customer')
    credits = db.relationship('CreditLedger', back_populates='customer')

    @property
    def current_credit_amount(self) -> float:
        total = 0
        for entry in self.credits:
            total += float(entry.amount)
        return round(total, 2)

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Customer {self.name}>"


class PricingRule(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    # 'percent' for percentage discount, 'amount' for flat dollar discount
    rule_type = db.Column(db.String(20), nullable=False)
    value = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    priority = db.Column(db.Integer, nullable=False, default=100)
    active = db.Column(db.Boolean, nullable=False, default=True)

    # Scope: either for a specific customer or for a group (or both None for global)
    customer_id = db.Column(db.Integer, db.ForeignKey('customer.id'), nullable=True)
    group_id = db.Column(db.Integer, db.ForeignKey('customer_group.id'), nullable=True)

    customer = db.relationship('Customer', foreign_keys=[customer_id])
    group = db.relationship('CustomerGroup', foreign_keys=[group_id])

    def __repr__(self) -> str:  # pragma: no cover
        scope = self.customer_id or self.group_id or 'global'
        return f"<PricingRule {self.rule_type}:{self.value} p{self.priority} {scope}>"


class Employee(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)

    sales = db.relationship('Sale', back_populates='employee')

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Employee {self.name}>"


class Sale(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    customer_id = db.Column(db.Integer, db.ForeignKey('customer.id'), nullable=True)
    employee_id = db.Column(db.Integer, db.ForeignKey('employee.id'), nullable=True)

    total_amount = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    total_profit = db.Column(db.Numeric(12, 2), nullable=False, default=0)

    customer = db.relationship('Customer', back_populates='sales')
    employee = db.relationship('Employee', back_populates='sales')
    items = db.relationship('SaleItem', back_populates='sale', cascade='all, delete-orphan')

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Sale {self.id} ${self.total_amount}>"


class SaleItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    sale_id = db.Column(db.Integer, db.ForeignKey('sale.id'), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)

    quantity = db.Column(db.Numeric(12, 2), nullable=False, default=1)
    unit_price = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    unit_cost = db.Column(db.Numeric(10, 2), nullable=False, default=0)

    sale = db.relationship('Sale', back_populates='items')
    product = db.relationship('Product')

    def __repr__(self) -> str:  # pragma: no cover
        return f"<SaleItem sale={self.sale_id} product={self.product_id}>"


class CreditLedger(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    customer_id = db.Column(db.Integer, db.ForeignKey('customer.id'), nullable=False)
    amount = db.Column(db.Numeric(10, 2), nullable=False, default=0)  # positive credit, negative charge
    note = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    customer = db.relationship('Customer', back_populates='credits')

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Credit {self.customer_id} {self.amount}>"
