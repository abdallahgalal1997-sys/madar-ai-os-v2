"""Storage-independent validation for the online channel. No network or user session handling."""
from urllib.parse import urlsplit
from madar import commercial, core


def publication(data):
    if not isinstance(data,dict) or set(data)!={'published','online_price','collection','description','image_url','expected_revision'}:
        raise core.Problem(400,'invalid_online_publication')
    if type(data['published']) is not bool or type(data['online_price']) is not int or not 1<=data['online_price']<=10**9:
        raise core.Problem(400,'invalid_online_publication')
    if type(data['expected_revision']) is not int or data['expected_revision']<0:
        raise core.Problem(400,'invalid_online_publication')
    for key,limit in (('collection',80),('description',2000),('image_url',1000)):
        if not isinstance(data[key],str) or len(data[key])>limit:
            raise core.Problem(400,'invalid_online_publication')
    url=data['image_url']
    if url:
        try:
            parsed=urlsplit(url)
            if (parsed.scheme!='https' or not parsed.hostname or parsed.username or parsed.password or
                any(c.isspace() or ord(c)<32 for c in url) or '\\' in url):
                raise ValueError()
        except ValueError:
            raise core.Problem(400,'invalid_online_image')
    return dict(data)


def checkout_lines(data):
    if not isinstance(data,dict) or set(data) not in ({'lines'},{'lines','offer'}) or not isinstance(data['lines'],list) or not 1<=len(data['lines'])<=30:
        raise core.Problem(400,'invalid_online_checkout')
    for line in data['lines']:
        if not isinstance(line,dict) or set(line)!={'product','qty','expected_unit_price'}:
            raise core.Problem(400,'invalid_online_checkout')
        core.field(line,'product'); core.integer(line,'qty',10000)
        if type(line['expected_unit_price']) is not int or not 1<=line['expected_unit_price']<=10**9:
            raise core.Problem(400,'invalid_online_checkout')
    if 'offer' in data:
        offer=data['offer']
        if not isinstance(offer,dict) or set(offer)!={'code','revision','expected_total'}:
            raise core.Problem(400,'invalid_online_offer')
        core.field(offer,'code',80)
        if type(offer['revision']) is not int or offer['revision']<1 or type(offer['expected_total']) is not int or not 1<=offer['expected_total']<=10**9:
            raise core.Problem(400,'invalid_online_offer')
    return data['lines']


def attribution(source, referral):
    # Attribution must be established by trusted server context, not by checkout JSON.
    if source=='ORGANIC' and referral is None:
        return source,referral
    if source=='DIRECT_REFERRAL' and isinstance(referral,str) and 1<=len(referral)<=128 and referral.strip()==referral:
        return source,referral
    # Affiliate attribution needs a validated partner identity and eligibility engine.
    raise core.Problem(400,'unsupported_online_attribution')


def price_checkout(data, lookup, offer_lookup=None, *, tier_name='retail'):
    lines=checkout_lines(data)
    if tier_name not in ('retail','wholesale') or (tier_name=='wholesale' and 'offer' in data):
        raise core.Problem(400,'invalid_online_checkout')
    cache={}
    def product_lookup(product):
        row=lookup(product)
        if not row or not row['published'] or not row['active']:
            raise core.Problem(404,'online_product_not_found')
        cache[product]=row
        return {'id':product,'price':row['online_price']}
    # The trusted lookup supplies the explicit channel price; never use a
    # client tier, internal-price fallback or client-set discounts.
    def calculate(discount):
        return commercial.calculate('owner',lines,discount,tier_name=tier_name,limits={},product_lookup=product_lookup,
                                    settings_lookup=lambda p:{'pack_size':1,tier_name+'_price':cache[p]['online_price']})
    result=calculate(0)
    if 'offer' not in data:
        return result
    requested=data['offer']; offer=offer_lookup(requested['code']) if offer_lookup else None
    if not offer or not offer['published'] or offer['revision']!=requested['revision'] or offer['fixed_total']!=requested['expected_total']:
        raise core.Problem(409,'online_offer_changed')
    if sum(l['qty'] for l in result)!=offer['quantity'] or any(offer['collection'] and cache[l['product']]['collection']!=offer['collection'] for l in result):
        raise core.Problem(409,'online_offer_ineligible')
    discount=sum(l['total'] for l in result)-offer['fixed_total']
    if discount<0:
        raise core.Problem(409,'online_offer_ineligible')
    return calculate(discount)


def offer_publication(data):
    if not isinstance(data,dict) or set(data)!={'published','title','quantity','fixed_total','collection','expected_revision'}:
        raise core.Problem(400,'invalid_online_offer')
    if type(data['published']) is not bool or type(data['quantity']) is not int or not 2<=data['quantity']<=30:
        raise core.Problem(400,'invalid_online_offer')
    if type(data['fixed_total']) is not int or not 1<=data['fixed_total']<=10**9 or type(data['expected_revision']) is not int or data['expected_revision']<0:
        raise core.Problem(400,'invalid_online_offer')
    core.field(data,'title',120)
    if not isinstance(data['collection'],str) or len(data['collection'])>80:
        raise core.Problem(400,'invalid_online_offer')
    return dict(data)


def public_item(row, available):
    return {'id':row['product'],'name':row['name'],'collection':row['collection'],
            'description':row['description'],'image_url':row['image_url'],
            'price':row['online_price'],'available':available,'revision':row['revision']}
