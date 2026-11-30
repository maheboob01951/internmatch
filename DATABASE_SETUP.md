# Keep accounts permanently (free) - Neon + Render

Why accounts disappeared: Render's free plan erases the app's files on every restart/redeploy,
and the old database was one of those files. The fix is to keep the data in a free Neon
database instead. Do this ONCE.

## 1. Create the free database (2 minutes, no credit card)
1. Go to https://neon.com and sign up (free plan).
2. Create a project (any name, e.g. `internmatch`).
3. On the project dashboard click **Connect**, turn ON **Connection pooling**,
   and copy the connection string. It looks like:
   `postgresql://user:password@ep-xxxx-pooler.region.aws.neon.tech/neondb?sslmode=require`

## 2. Give it to your Render service
1. Render dashboard -> your InternMatch service -> **Environment**.
2. Add variable `DATABASE_URL` = the string you copied.
3. Add variable `SECRET_KEY` = any long random text (keeps logins valid across restarts).
4. Save. Upload this updated project (git push) so Render redeploys.

On the first start the app creates its tables in Neon by itself and copies over the data from
the bundled `internmatch.db`. After that, every account, saved internship and tracker entry
lives in Neon and survives every restart and deploy.

## 3. Check it works
1. Register a new account and log out.
2. In Render click **Manual Deploy -> Restart** (or wait for it to sleep and wake).
3. Log in again with the same email and password. It works, and the user also shows up in
   the Neon dashboard under **Tables -> users**.

## Notes
* Running on your own computer without `DATABASE_URL` still uses the local `internmatch.db`.
* To go back to the old behaviour, delete the `DATABASE_URL` variable.
* Neon's free database sleeps after 5 minutes without use, so the first request after a quiet
  period can take a second longer. Nothing is lost.
