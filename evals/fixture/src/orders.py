import csv

EXPORT_LIMIT = 100
FIELDS = ["order_id", "created", "amount", "payment_status"]


def line_total(price, quantity, discount_rate=0.0):
    return round(price * quantity * (1 - discount_rate))


def order_total(lines):
    return sum(line_total(line["price"], line["quantity"], line.get("discount_rate", 0.0)) for line in lines)


def export_orders_csv(orders, path, limit=EXPORT_LIMIT):
    rows = orders[:limit]
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)
