<h1 align="center">
  FreezeMan
</h1>
<p align="center">
  <a href="https://codecov.io/gh/c3g/freezeman">
    <img src="https://codecov.io/gh/c3g/freezeman/branch/master/graph/badge.svg" />
  </a>
</p>

<p align="center">
  <a href="#installation">Installation</a> •
  <a href="#license">License</a>
</p>

<p>
  <b>
    FreezeMan is a freezer management system designed to manage the storage and tracking of biological samples in a laboratory environment.
  </b>
</p>

## Installation

```bash
# Clone the repository
git clone https://github.com/c3g/freezeman
cd freezeman
git -c url.https://github.com/.insteadOf=git://github.com/ submodule update --init --recursive
```

The `.gitmodules` files use `git://` URLs, which GitHub no longer serves.
The `-c` option rewrites them to HTTPS for this command, also in the nested submodules.
Do not use `git config` for this rewrite: the submodule clones do not read the
`.git/config` of this repository, so they still use `git://` and hang.

Next, follow the instructions in [/backend/](./backend/) and
[/frontend/](./frontend/).

## License

FreezeMan is licensed under the GNU LGPL version 3
&copy; [C3G, McGill University](http://www.computationalgenomics.ca/)

Portions copyright: Django Software Foundation and individual
contributors to the Django project. See relevant licenses:

- `/backend/templates/admin/base_site.html`

Portions copyright: Bojan Mihelac and individual contributors to the
`django-import-export` project.
