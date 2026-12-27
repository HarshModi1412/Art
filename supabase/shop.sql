-- Shops on the internet (docs/designs/shop-hosting.md). Run once, after schema.sql and site.sql.
-- Only adds: nothing that exists is changed.

-- What shoppers do in a published shop, until the seller's phone collects it. Never written
-- into user_state: that row is saved whole by the phone, which would erase it.
--   for the phone:       order, customer, review, visit, cancel
--   for the function:    site (what is published), session, intent (Razorpay), chat (WhatsApp links)
create table if not exists public.shop_records (
    id          bigint generated always as identity primary key,
    email       text        not null references public.users(email) on delete cascade,
    kind        text        not null,
    key         text        not null,
    data        jsonb       not null default '{}'::jsonb,
    taken_at    timestamptz,                  -- when a phone last picked it up
    taken_by    text,                         -- which phone that was
    created_at  timestamptz not null default now(),
    unique (email, kind, key)
);
create index if not exists shop_records_key_idx on public.shop_records (kind, key);

-- Only the functions' secret key reads or writes it.
alter table public.shop_records enable row level security;

-- Orders of one shop are saved one at a time, and numbered (id) only then. So once an order is
-- saved, every order with a lower id can be seen, and shop.ts can tell who was first for the
-- last piece. Without this, two orders in the same instant can both believe they were.
create or replace function public.shop_order_in_turn() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
    perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(new.email, 0));
    new.id := pg_catalog.nextval('public.shop_records_id_seq'::pg_catalog.regclass);
    return new;
end $$;
create or replace trigger shop_order_in_turn before insert on public.shop_records
    for each row when (new.kind = 'order') execute function public.shop_order_in_turn();

-- Shop pages and pictures, readable by anyone.
insert into storage.buckets (id, name, public) values ('shops', 'shops', true)
on conflict (id) do nothing;
