# Publishing to the Statamic Marketplace

Installed addons that are not on the Statamic Marketplace appear in **CP > Addons > Installed** only under "Unlisted Addons" (name and package). To get a card with an image, a details page with the description, and "View on Marketplace", the addon must be a Marketplace product. The CP finds it by its **Composer package name**, so `codigo/statamic-environment-colours` must be the same on Packagist and on the Marketplace.

Checked against [statamic.dev: Building an addon](https://statamic.dev/addons/building-an-addon) and [statamic.com/sell](https://statamic.com/sell) on 2026-12-11. The vendor name `codigo` was free on Packagist on that date.

## 1. Prepare `composer.json`

The addon already has what Statamic needs: `"type": "statamic-addon"`, the `extra.statamic` block (`name`, `description`), the service provider under `extra.laravel.providers`, and keywords. Before publishing:

- **Remove the `"version": "1.0.0"` line.** Packagist takes versions from git tags, and a `version` field conflicts with them. A path repository install, like Constructure's, still works without it.
- Optionally add to `extra.statamic`: `"developer": "Codigo"` and `"developer-url": "https://…"` (shown by the CP), and add `"homepage"` and `"support": {"issues": "https://github.com/…/issues"}` at the top level.
- Run `composer validate`.

## 2. Public GitHub repository

```bash
cd statamic-environment-colours
git init && git add . && git commit -m "Environment Colours 1.0.0"
git branch -M main
git remote add origin git@github.com:<owner>/statamic-environment-colours.git
git push -u origin main
git tag v1.0.0 && git push origin v1.0.0
```

The repository must be public for a free Packagist package. Keep `README.md`, `CHANGELOG.md` and `LICENSE` in the root.

## 3. Packagist

1. Sign in at [packagist.org](https://packagist.org) (signing in with GitHub is easiest).
2. **Submit** > paste the repository URL > **Check** > **Submit**. The name comes from `composer.json`.
3. Turn on auto-update: with a GitHub login Packagist normally sets the webhook itself; otherwise follow the instructions on the package page.
4. Check that `composer require codigo/statamic-environment-colours` works on a test site.

## 4. Statamic Marketplace

1. Go to [statamic.com/sell](https://statamic.com/sell) and become a seller: name your shop, then connect GitHub (and Stripe, only needed to sell paid addons).
2. In the seller dashboard, **create a product**: type Addon, link the GitHub repository and the Packagist package `codigo/statamic-environment-colours`, price **Free**.
3. Add the description (the README text works well), the cover image and the product image/logo. The CP's addon card and details page show this Marketplace content.
4. The product starts as a draft: preview it, then **publish**.

## 5. Check in a site

The CP reads Marketplace data when it builds its addon manifest. After publishing:

```bash
php please addons:discover          # Docker: docker compose exec statamic php please addons:discover
php artisan cache:clear
```

The addon should now show under **CP > Addons > Installed** as a card, with its details page. This also works for Constructure's path-repository install, because the match is by package name.

## Releasing updates

1. Update `CHANGELOG.md`, commit.
2. `git tag v1.0.1 && git push origin main v1.0.1`
3. Packagist picks up the tag. The Marketplace and the CP's "update available" use the Packagist versions.

In Constructure, copy the new files into `statamic/addons/codigo/statamic-environment-colours` (or switch the site to the Packagist package: remove the `addons/*/*` path repository and the folder, then `composer require codigo/statamic-environment-colours`).
