from decimal import Decimal, InvalidOperation
from typing import Optional

from . import db
from .models import PricingRule, Product, Customer, CustomerGroup


def parse_decimal(value: str) -> Decimal:
    if value is None:
        return Decimal('0')
    try:
        return Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        return Decimal('0')


def apply_best_pricing_rule(customer_id: Optional[int], product: Product, base_price) -> Decimal:
    # For MVP, rules do not vary by product; they are customer/group-scoped
    price = Decimal(str(base_price))
    if not customer_id:
        return price
    customer: Customer = Customer.query.get(customer_id)
    if not customer:
        return price

    # Collect active rules for the customer and their group
    query = PricingRule.query.filter_by(active=True)
    rules = []
    rules.extend(query.filter(PricingRule.customer_id == customer.id).all())
    if customer.group_id:
        rules.extend(query.filter(PricingRule.group_id == customer.group_id).all())

    if not rules:
        return price

    # Sort by priority (lower first)
    rules.sort(key=lambda r: r.priority)

    best_price = price
    for rule in rules:
        if rule.rule_type == 'percent':
            discounted = price * (Decimal('1') - (Decimal(str(rule.value)) / Decimal('100')))
        else:
            discounted = price - Decimal(str(rule.value))
        if discounted < best_price:
            best_price = max(discounted, Decimal('0'))
    return best_price.quantize(Decimal('0.01'))
