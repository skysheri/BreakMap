from service import price

def quote(amount):
    return {"price": price(amount)}
