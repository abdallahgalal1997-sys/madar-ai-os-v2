"""Categorized test catalog, built via real API in an isolated demo database."""
from uuid import uuid4
from luxe_demo import seed as base_seed

def seed(f):
    c,o,cid=base_seed(f)
    for cat,items in [('زيوت طبيعية 100 مل',[('زيت الأرجان 100 مل',7500,6),('زيت الترمس 100 مل',6500,12)]),('مستحضرات التجميل',[('كريم بانثينول 100 جم',9500,12),('كريم الشعر 200 جم',12000,6)])]:
        category=f.request(c+'/product-categories',o,{'name':cat},uuid4())[0]['id']
        for name,price,pack in items:
            pid=f.request(c+'/products',o,{'name':name,'price':price,'stock':500,'category':category})[0]['id']
            f.request(c+'/products/'+pid+'/commercial',o,{'pack_size':pack,'wholesale_price':price-1000,'retail_price':price,'revision':0},uuid4())
    return c,o,cid
