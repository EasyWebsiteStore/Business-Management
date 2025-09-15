from flask import Blueprint, render_template, redirect, url_for, request, flash, send_file
from datetime import datetime
from io import StringIO
import csv

from . import db
from .models import (
    Product,
    Customer,
    CustomerGroup,
    PricingRule,
    Employee,
    Sale,
    SaleItem,
    CreditLedger,
)
from .utils import apply_best_pricing_rule, parse_decimal


bp = Blueprint('main', __name__)


@bp.route('/')
def index():
    total_revenue = db.session.query(db.func.coalesce(db.func.sum(Sale.total_amount), 0)).scalar() or 0
    total_profit = db.session.query(db.func.coalesce(db.func.sum(Sale.total_profit), 0)).scalar() or 0
    product_count = Product.query.count()
    customer_count = Customer.query.count()
    employee_count = Employee.query.count()
    return render_template(
        'index.html',
        total_revenue=total_revenue,
        total_profit=total_profit,
        product_count=product_count,
        customer_count=customer_count,
        employee_count=employee_count,
    )


# Products
@bp.route('/products')
def products():
    items = Product.query.order_by(Product.category, Product.name).all()
    return render_template('products.html', items=items)


@bp.route('/products/new', methods=['GET', 'POST'])
def product_new():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        category = request.form.get('category', '').strip()
        cost_price = parse_decimal(request.form.get('cost_price'))
        sale_price = parse_decimal(request.form.get('sale_price'))
        if not name or not category:
            flash('Name and category are required.', 'error')
            return redirect(url_for('main.product_new'))
        db.session.add(Product(name=name, category=category, cost_price=cost_price, sale_price=sale_price))
        db.session.commit()
        flash('Product created.', 'success')
        return redirect(url_for('main.products'))
    return render_template('product_form.html', item=None)


@bp.route('/products/<int:product_id>/edit', methods=['GET', 'POST'])
def product_edit(product_id: int):
    item = Product.query.get_or_404(product_id)
    if request.method == 'POST':
        item.name = request.form.get('name', '').strip()
        item.category = request.form.get('category', '').strip()
        item.cost_price = parse_decimal(request.form.get('cost_price'))
        item.sale_price = parse_decimal(request.form.get('sale_price'))
        db.session.commit()
        flash('Product updated.', 'success')
        return redirect(url_for('main.products'))
    return render_template('product_form.html', item=item)


@bp.route('/products/<int:product_id>/delete', methods=['POST'])
def product_delete(product_id: int):
    item = Product.query.get_or_404(product_id)
    db.session.delete(item)
    db.session.commit()
    flash('Product deleted.', 'success')
    return redirect(url_for('main.products'))


# Customers and groups
@bp.route('/customers')
def customers():
    customers = Customer.query.order_by(Customer.name).all()
    groups = CustomerGroup.query.order_by(CustomerGroup.name).all()
    return render_template('customers.html', customers=customers, groups=groups)


@bp.route('/customers/new', methods=['GET', 'POST'])
def customer_new():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip()
        phone = request.form.get('phone', '').strip()
        group_id = request.form.get('group_id')
        group = CustomerGroup.query.get(group_id) if group_id else None
        customer = Customer(name=name, email=email or None, phone=phone or None, group=group)
        db.session.add(customer)
        db.session.commit()
        flash('Customer created.', 'success')
        return redirect(url_for('main.customers'))
    groups = CustomerGroup.query.order_by(CustomerGroup.name).all()
    return render_template('customer_form.html', customer=None, groups=groups)


@bp.route('/customers/<int:customer_id>')
def customer_detail(customer_id: int):
    customer = Customer.query.get_or_404(customer_id)
    credits = customer.current_credit_amount
    ledgers = CreditLedger.query.filter_by(customer_id=customer.id).order_by(CreditLedger.created_at.desc()).all()
    sales = Sale.query.filter_by(customer_id=customer.id).order_by(Sale.created_at.desc()).all()
    rules = PricingRule.query.filter(
        (PricingRule.customer_id == customer.id) |
        ((PricingRule.group_id == customer.group_id) if customer.group_id else False)
    ).order_by(PricingRule.priority.asc()).all()
    return render_template('customer_detail.html', customer=customer, credits=credits, ledgers=ledgers, sales=sales, rules=rules)


@bp.route('/customers/<int:customer_id>/edit', methods=['GET', 'POST'])
def customer_edit(customer_id: int):
    customer = Customer.query.get_or_404(customer_id)
    if request.method == 'POST':
        customer.name = request.form.get('name', '').strip()
        customer.email = request.form.get('email', '').strip() or None
        customer.phone = request.form.get('phone', '').strip() or None
        group_id = request.form.get('group_id')
        customer.group_id = int(group_id) if group_id else None
        db.session.commit()
        flash('Customer updated.', 'success')
        return redirect(url_for('main.customers'))
    groups = CustomerGroup.query.order_by(CustomerGroup.name).all()
    return render_template('customer_form.html', customer=customer, groups=groups)


@bp.route('/customers/<int:customer_id>/credit', methods=['POST'])
def customer_credit_adjust(customer_id: int):
    customer = Customer.query.get_or_404(customer_id)
    amount = parse_decimal(request.form.get('amount'))
    note = request.form.get('note', '').strip() or None
    if amount == 0:
        flash('Amount must be non-zero.', 'error')
        return redirect(url_for('main.customer_detail', customer_id=customer.id))
    entry = CreditLedger(customer_id=customer.id, amount=amount, note=note)
    db.session.add(entry)
    db.session.commit()
    flash('Credit adjusted.', 'success')
    return redirect(url_for('main.customer_detail', customer_id=customer.id))


@bp.route('/groups/new', methods=['POST'])
def group_new():
    name = request.form.get('name', '').strip()
    if not name:
        flash('Group name required.', 'error')
        return redirect(url_for('main.customers'))
    db.session.add(CustomerGroup(name=name))
    db.session.commit()
    flash('Group created.', 'success')
    return redirect(url_for('main.customers'))


@bp.route('/pricing-rules/new', methods=['POST'])
def pricing_rule_new():
    rule_type = request.form.get('rule_type')  # percent or amount
    value = parse_decimal(request.form.get('value'))
    customer_id = request.form.get('customer_id') or None
    group_id = request.form.get('group_id') or None
    priority = int(request.form.get('priority') or 100)
    if rule_type not in ('percent', 'amount'):
        flash('Invalid rule type.', 'error')
        return redirect(request.referrer or url_for('main.customers'))
    rule = PricingRule(
        rule_type=rule_type,
        value=value,
        customer_id=int(customer_id) if customer_id else None,
        group_id=int(group_id) if group_id else None,
        priority=priority,
        active=True,
    )
    db.session.add(rule)
    db.session.commit()
    flash('Pricing rule created.', 'success')
    return redirect(request.referrer or url_for('main.customers'))


# Employees
@bp.route('/employees')
def employees():
    items = Employee.query.order_by(Employee.name).all()
    return render_template('employees.html', items=items)


@bp.route('/employees/new', methods=['GET', 'POST'])
def employee_new():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        if not name:
            flash('Name required.', 'error')
            return redirect(url_for('main.employee_new'))
        db.session.add(Employee(name=name))
        db.session.commit()
        flash('Employee created.', 'success')
        return redirect(url_for('main.employees'))
    return render_template('employee_form.html', item=None)


@bp.route('/employees/<int:employee_id>/edit', methods=['GET', 'POST'])
def employee_edit(employee_id: int):
    item = Employee.query.get_or_404(employee_id)
    if request.method == 'POST':
        item.name = request.form.get('name', '').strip()
        db.session.commit()
        flash('Employee updated.', 'success')
        return redirect(url_for('main.employees'))
    return render_template('employee_form.html', item=item)


# Sales
@bp.route('/sales')
def sales_list():
    sales = Sale.query.order_by(Sale.created_at.desc()).all()
    return render_template('sales_list.html', sales=sales)


@bp.route('/sales/new', methods=['GET', 'POST'])
def sales_new():
    products = Product.query.order_by(Product.category, Product.name).all()
    customers = Customer.query.order_by(Customer.name).all()
    employees = Employee.query.order_by(Employee.name).all()
    if request.method == 'POST':
        customer_id = int(request.form.get('customer_id')) if request.form.get('customer_id') else None
        employee_id = int(request.form.get('employee_id')) if request.form.get('employee_id') else None
        sale = Sale(customer_id=customer_id, employee_id=employee_id)
        db.session.add(sale)
        total_amount = 0
        total_cost = 0
        line_count = int(request.form.get('line_count') or 0)
        for i in range(line_count):
            product_id = request.form.get(f'product_{i}')
            quantity = parse_decimal(request.form.get(f'quantity_{i}') or '0')
            override_price_raw = request.form.get(f'override_price_{i}')
            if not product_id or quantity <= 0:
                continue
            product = Product.query.get(int(product_id))
            base_price = product.sale_price
            final_price = base_price
            if override_price_raw:
                final_price = parse_decimal(override_price_raw)
            else:
                # apply best pricing rule for customer/group
                final_price = apply_best_pricing_rule(customer_id, product, base_price)
            line_total = float(final_price) * float(quantity)
            line_cost = float(product.cost_price) * float(quantity)
            total_amount += line_total
            total_cost += line_cost
            db.session.add(SaleItem(
                sale=sale,
                product_id=product.id,
                quantity=quantity,
                unit_price=final_price,
                unit_cost=product.cost_price,
            ))
        sale.total_amount = round(total_amount, 2)
        sale.total_profit = round(total_amount - total_cost, 2)
        db.session.commit()
        flash('Sale recorded.', 'success')
        return redirect(url_for('main.sales_list'))
    return render_template('sales_new.html', products=products, customers=customers, employees=employees)


# Credit report export
@bp.route('/reports/credits')
def report_credits():
    customers = Customer.query.order_by(Customer.name).all()
    return render_template('reports_credits.html', customers=customers)


@bp.route('/reports/credits.csv')
def report_credits_csv():
    si = StringIO()
    writer = csv.writer(si)
    writer.writerow(['Customer', 'Email', 'Phone', 'Group', 'Current Credit'])
    rows = (
        db.session.query(
            Customer.name,
            Customer.email,
            Customer.phone,
            CustomerGroup.name.label('group_name'),
        )
        .outerjoin(CustomerGroup, Customer.group_id == CustomerGroup.id)
        .all()
    )
    for name, email, phone, group_name in rows:
        customer = Customer.query.filter_by(name=name, email=email, phone=phone).first()
        credit = customer.current_credit_amount if customer else 0
        writer.writerow([name, email or '', phone or '', group_name or '', f"{credit:.2f}"])
    si.seek(0)
    return send_file(
        si,
        mimetype='text/csv',
        as_attachment=True,
        download_name=f'credit_report_{datetime.now().strftime("%Y%m%d_%H%M%S")}.csv',
    )


# Simple analytics page
@bp.route('/analytics')
def analytics():
    daily = (
        db.session.query(db.func.date(Sale.created_at), db.func.sum(Sale.total_amount))
        .group_by(db.func.date(Sale.created_at))
        .order_by(db.func.date(Sale.created_at).desc())
        .limit(30)
        .all()
    )
    top_products = (
        db.session.query(Product.name, db.func.sum(SaleItem.quantity))
        .join(SaleItem, SaleItem.product_id == Product.id)
        .group_by(Product.id)
        .order_by(db.func.sum(SaleItem.quantity).desc())
        .limit(10)
        .all()
    )
    employees = (
        db.session.query(Employee.name, db.func.count(Sale.id), db.func.sum(Sale.total_amount))
        .outerjoin(Sale, Sale.employee_id == Employee.id)
        .group_by(Employee.id)
        .order_by(db.func.sum(Sale.total_amount).desc())
        .all()
    )
    return render_template('analytics.html', daily=daily, top_products=top_products, employees=employees)
