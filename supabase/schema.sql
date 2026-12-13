-- SupplyMap accounts. Paste all of this into Supabase → SQL Editor → New query → Run. Safe to run again.

-- One row per user: their plan. Users can read their own row; only the payment webhook can change the plan.
create table if not exists public.profiles (
  id uuid primary key references auth.users (id) on delete cascade,
  email text,
  plan text not null default 'free' check (plan in ('free', 'pro', 'team')),
  pro_until timestamptz,
  polar_customer_id text,
  polar_subscription_id text,
  email_alerts boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
alter table public.profiles enable row level security;
drop policy if exists "read own profile" on public.profiles;
create policy "read own profile" on public.profiles for select to authenticated using (auth.uid() = id);
-- users may only switch their own email alerts on or off
revoke all on public.profiles from anon, authenticated;
grant select on public.profiles to authenticated;
grant update (email_alerts) on public.profiles to authenticated;
drop policy if exists "update own alerts" on public.profiles;
create policy "update own alerts" on public.profiles for update to authenticated using (auth.uid() = id) with check (auth.uid() = id);

-- Make a profile for every new sign-in. A payment made before signing up is picked up by email.
create or replace function public.handle_new_user() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  insert into public.profiles (id, email) values (new.id, lower(new.email)) on conflict (id) do nothing;
  update public.profiles p set plan = e.plan, pro_until = e.pro_until,
         polar_customer_id = e.polar_customer_id, polar_subscription_id = e.polar_subscription_id
    from public.pending_subscriptions e where p.id = new.id and e.email = lower(new.email);
  delete from public.pending_subscriptions where email = lower(new.email);
  return new;
end $$;

-- Payments from people who haven't signed in yet, matched by email when they do.
create table if not exists public.pending_subscriptions (
  email text primary key,
  plan text not null,
  pro_until timestamptz,
  polar_customer_id text,
  polar_subscription_id text,
  updated_at timestamptz not null default now()
);
alter table public.pending_subscriptions enable row level security;
revoke all on public.pending_subscriptions from anon, authenticated;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created after insert on auth.users for each row execute function public.handle_new_user();

-- Watchlist, synced across devices. Each user sees and changes only their own rows.
create table if not exists public.watchlist (
  user_id uuid not null references auth.users (id) on delete cascade default auth.uid(),
  industry text not null,
  name text not null,
  created_at timestamptz not null default now(),
  primary key (user_id, industry, name)
);
alter table public.watchlist enable row level security;
revoke all on public.watchlist from anon;
grant select, insert, delete on public.watchlist to authenticated;
drop policy if exists "own watchlist" on public.watchlist;
create policy "own watchlist" on public.watchlist for all to authenticated using (auth.uid() = user_id) with check (auth.uid() = user_id);

-- The payment webhook (service role) needs these, because new tables get no access by default in this project.
grant usage on schema public to service_role;
grant all on public.profiles, public.pending_subscriptions, public.watchlist to service_role;
