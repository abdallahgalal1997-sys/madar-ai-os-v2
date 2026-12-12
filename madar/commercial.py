"""Commercial settings and server-side integer-cent calculation shared across storage backends."""
from madar import core, procurement_storage as st

TIERS=('standard','wholesale','retail')

def policy(db,company,*,postgres=False):
    row=st.one(db,'SELECT rep_discount_bps,rep_bonus_bps FROM commercial_policies WHERE company=?',(company,),postgres=postgres)
    return dict(row) if row else {'rep_discount_bps':0,'rep_bonus_bps':0}

def configure(db,company,user,role,data,*,postgres=False):
    core.require_role(role,'owner')
    if set(data)!={'rep_discount_bps','rep_bonus_bps'} or any(type(v) is not int or not 0<=v<=10000 for v in data.values()):
        raise core.Problem(400,'invalid_commercial_policy')
    st.execute(db,'INSERT INTO commercial_policies VALUES (?,?,?) ON CONFLICT(company) DO UPDATE SET rep_discount_bps=excluded.rep_discount_bps,rep_bonus_bps=excluded.rep_bonus_bps',(company,data['rep_discount_bps'],data['rep_bonus_bps']),postgres=postgres)
    st.audit(db,company,user,'commercial.policy',company,data,postgres=postgres)
    return policy(db,company,postgres=postgres)

DEFAULT_PRODUCT_SETTINGS = {'pack_size':1,'wholesale_price':None,'retail_price':None,'revision':0}


def product_settings(db,company,product,*,postgres=False):
    row=st.one(db,'SELECT pack_size,wholesale_price,retail_price,revision FROM commercial_products WHERE company=? AND product=?',(company,product),postgres=postgres)
    return dict(row) if row else DEFAULT_PRODUCT_SETTINGS.copy()

def configure_product(db,company,user,role,product,data,*,postgres=False):
    core.require_role(role,'owner')
    if not st.one(db,'SELECT id FROM products WHERE company=? AND id=?',(company,product),postgres=postgres): raise core.Problem(404,'product_not_found')
    if set(data)!={'pack_size','wholesale_price','retail_price','revision'} or type(data['revision']) is not int: raise core.Problem(400,'invalid_commercial_product')
    pack=core.integer(data,'pack_size',10000)
    for k in ('wholesale_price','retail_price'):
        if data[k] is not None: core.integer(data,k)
    current=product_settings(db,company,product,postgres=postgres)
    if data['revision']!=current['revision']: raise core.Problem(409,'product_changed')
    st.execute(db,'INSERT INTO commercial_products VALUES (?,?,?,?,?,?) ON CONFLICT(company,product) DO UPDATE SET pack_size=excluded.pack_size,wholesale_price=excluded.wholesale_price,retail_price=excluded.retail_price,revision=excluded.revision',(company,product,pack,data['wholesale_price'],data['retail_price'],current['revision']+1),postgres=postgres)
    st.audit(db,company,user,'commercial.product',product,data,postgres=postgres)
    return product_settings(db,company,product,postgres=postgres)

def tier(db,company,customer,*,postgres=False):
    row=st.one(db,'SELECT price_tier FROM commercial_customers WHERE company=? AND customer=?',(company,customer),postgres=postgres)
    return row['price_tier'] if row else 'standard'

def configure_customer(db,company,user,role,customer,data,*,postgres=False):
    core.require_role(role,'owner')
    if postgres:
        if not st.one(db,"SELECT id FROM customers WHERE company=? AND id=?",(company,customer),postgres=True):
            raise core.Problem(404,"customer_not_found")
    else: core.permitted_customer(db,company,user,role,customer)
    if set(data)!={'price_tier'} or data['price_tier'] not in TIERS: raise core.Problem(400,'invalid_price_tier')
    st.execute(db,'INSERT INTO commercial_customers VALUES (?,?,?) ON CONFLICT(company,customer) DO UPDATE SET price_tier=excluded.price_tier',(company,customer,data['price_tier']),postgres=postgres)
    st.audit(db,company,user,'commercial.customer',customer,data,postgres=postgres)
    return data

def resolve_price(db,company,customer,product):
    cfg=product_settings(db,company,product['id'])
    return cfg.get(tier(db,company,customer)+'_price') or product['price']

def prepare(db,company,customer,role,lines,document_discount):
    return calculate(role, lines, document_discount, tier_name=tier(db,company,customer),
                     limits=policy(db,company),
                     product_lookup=lambda product: core.sale_product(db,company,product),
                     settings_lookup=lambda product: product_settings(db,company,product))

def calculate(role, lines, document_discount, *, tier_name, limits, product_lookup, settings_lookup):
    # Storage-independent integer-cent pricing; caller owns authorization and transaction.
    if type(document_discount) is not int or document_discount<0: raise core.Problem(400,'invalid_sales_discount')
    if not isinstance(lines,list) or not 1<=len(lines)<=30: raise core.Problem(400,'invalid_sales_batch')
    seen=set(); out=[]
    for line in lines:
        if not isinstance(line,dict) or set(line)-{'product','qty','expected_unit_price','discount_per_unit','unit','expected_pack_size','bonus_qty'}: raise core.Problem(400,'invalid_sales_batch')
        p=product_lookup(core.field(line,'product')); cfg=settings_lookup(p['id'])
        if p['id'] in seen: raise core.Problem(400,'duplicate_sales_product')
        seen.add(p['id']); unit=line.get('unit','piece'); quantity=core.integer(line,'qty',10000)
        if unit not in ('piece','carton') or (unit=='carton' and cfg['pack_size']<=1): raise core.Problem(400,'invalid_sales_unit')
        pack=cfg['pack_size'] if unit=='carton' else 1
        if unit=='carton' and (type(line.get('expected_pack_size')) is not int or line['expected_pack_size']!=pack): raise core.Problem(409,'sales_pack_changed')
        paid=quantity*pack; bonus=line.get('bonus_qty',0)
        if type(bonus) is not int or bonus<0 or paid+bonus>10000: raise core.Problem(400,'invalid_sales_quantity')
        price=(cfg.get(tier_name+'_price') or p['price'])
        if type(line.get('expected_unit_price')) is not int or line['expected_unit_price']!=price: raise core.Problem(409,'sales_price_changed')
        discount=line.get('discount_per_unit',0)
        if type(discount) is not int or not 0<=discount<price: raise core.Problem(400,'invalid_sales_discount')
        if role=='rep' and (bonus*10000>paid*limits['rep_bonus_bps'] or discount*10000>price*limits['rep_discount_bps']): raise core.Problem(403,'commercial_limit')
        out.append(dict(product=p['id'],qty=paid+bonus,paid_qty=paid,bonus_qty=bonus,unit=unit,pack_size=pack,list_price=price,discount_per_unit=discount,price_tier=tier_name,subtotal=paid*(price-discount)))
    subtotal=sum(l['subtotal'] for l in out)
    if document_discount>=subtotal: raise core.Problem(400,'invalid_sales_discount')
    # Allocate integer cents deterministically, no rounding loss.
    cumulative=allocated=0
    for l in out:
        cumulative+=l['subtotal']; target=document_discount*cumulative//subtotal
        l['allocated_discount']=target-allocated; allocated=target
        l['total']=l['subtotal']-l['allocated_discount']
        if l['total']<l['qty']: raise core.Problem(400,'invalid_sales_discount') # positive proportional returns
        if role=='rep' and (l['paid_qty']*l['discount_per_unit']+l['allocated_discount'])*10000>l['paid_qty']*l['list_price']*limits['rep_discount_bps']: raise core.Problem(403,'commercial_limit')
    return out
