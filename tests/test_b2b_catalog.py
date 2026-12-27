"""B2B contract: company-bound wholesale prices for a reviewed linked customer.
All identities and values are synthetic. No public launch or new sales engine.
"""
import unittest
from uuid import uuid4
from contextlib import closing
from psycopg.conninfo import make_conninfo
from madar import core, postgres_tenant
from test_postgres_public_mutations import ScopedMutationTests


class PrivateB2BCatalogTests(unittest.TestCase):
    def test_private_catalog_requires_approved_wholesale_customer(self):
        fixture = ScopedMutationTests("test_scoped_last_stock_replay_price_and_role_denial")
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        c=fixture.c
        owner=fixture.login("approval@example.test")
        fixture.publish(owner)
        wholesale, linked=fixture.buyer(owner,"b2b-approved@example.test","01013555551")
        retail, other=fixture.buyer(owner,"b2b-retail@example.test","01013555552")
        product=fixture.product
        company=fixture.company
        c.request(fixture.path+"/products/"+product+"/commercial",fixture.owner,
                  data={"pack_size":12,"wholesale_price":700,"retail_price":1000,"revision":0},key=uuid4())
        c.request(fixture.path+"/customers/"+linked["customer"]+"/commercial",fixture.owner,
                  data={"price_tier":"wholesale"},key=uuid4())
        public=fixture.req("/catalog")[0]
        self.assertEqual(900,next(p["price"] for p in public["products"] if p["id"]==product))
        reader=c.server.blanca_pilot.public_reader
        self.assertTrue(callable(getattr(reader,"b2b_catalog",None)),"MADAR-B2B-CATALOG")
        def token(cookie):
            return cookie.split("=",1)[1]
        quote=reader.b2b_catalog(token(wholesale))
        item=next(p for p in quote["products"] if p["id"]==product)
        self.assertEqual(700,item["price"])
        self.assertEqual(12,item["pack_size"])
        self.assertNotIn("retail_price",item)
        self.assertNotIn("wholesale_price",item)
        self.assertNotIn("customer",quote)
        for who in (token(retail),token(owner),""):
            with self.assertRaises(core.Problem) as err:
                reader.b2b_catalog(who)
            self.assertIn(err.exception.status,(401,403))
        dsn=make_conninfo(c.dsn,**fixture.public_credentials)
        with closing(c.pg.connect(dsn,c.schema)) as db,postgres_tenant.tenant_transaction(db,c.schema,company):
            with self.assertRaises(c.pg.DatabaseError):
                db.execute("SELECT wholesale_price FROM commercial_products")
        # Revoking the owner's price tier takes effect immediately in the same session.
        c.request(fixture.path+"/customers/"+linked["customer"]+"/commercial",fixture.owner,
                  data={"price_tier":"standard"},key=uuid4())
        with self.assertRaises(core.Problem) as err:
            reader.b2b_catalog(token(wholesale))
        self.assertIn(err.exception.status,(401,403))
        c.request(fixture.path+"/customers/"+linked["customer"]+"/commercial",fixture.owner,
                  data={"price_tier":"wholesale"},key=uuid4())
        fixture.req("/logout",{},cookie=wholesale)
        with self.assertRaises(core.Problem) as err:
            reader.b2b_catalog(token(wholesale))
        self.assertIn(err.exception.status,(401,403))
