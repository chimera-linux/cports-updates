import datetime
import json
import os
import pathlib
import subprocess
import sys

if "GITHUB_TOKEN" not in os.environ:
    print("skipping pull requests")
    no_github = True
else:
    no_github = False

# thanks wezm for reference in https://codeberg.org/wezm/cports-updates/src/branch/main/src/github.rs
pr_body = r"""pageInfo {
  hasNextPage
  endCursor
}
nodes {
  number
  title
  url
  isDraft
  commits(first: 100) {
    nodes {
      commit {
        message
      }
    }
  }
}"""

order_by = r"{field: CREATED_AT, direction: DESC}"

query_after = f"""query=query($owner:String!, $name:String!, $after:String) {{
  repository(owner: $owner, name: $name) {{
    pullRequests(first: 100, after: $after, states: OPEN, orderBy: {order_by}) {{
      {pr_body}
    }}
  }}
}}"""

query_no_after = f"""query=query($owner:String!, $name:String!) {{
  repository(owner: $owner, name: $name) {{
    pullRequests(first: 100, states: OPEN, orderBy: {order_by}) {{
      {pr_body}
    }}
  }}
}}"""


def fetch_prs():
    if no_github:
        return {}

    batchn = 1
    cursor = None
    fetch_fresh = True
    prs = []

    print("fetching pull requests...")

    while fetch_fresh:
        if cursor:
            query = query_after
        else:
            query = query_no_after
        print(f"fetching PR commits batch {batchn}...")
        cmd = [
            "gh",
            "api",
            "graphql",
            "-f",
            query,
            "-F",
            "owner=chimera-linux",
            "-F",
            "name=cports",
        ]
        if cursor:
            cmd += ["-F", f"after={cursor}"]
        subp = subprocess.run(cmd, capture_output=True, check=False)
        if subp.returncode != 0:
            print("fetching PRs failed", subp.stdout.decode())
            break
        jsv = json.loads(subp.stdout.decode())["data"]["repository"]["pullRequests"]
        pinfo = jsv["pageInfo"]
        nodes = jsv["nodes"]
        # build the PR list
        for node in nodes:
            prnum = node["number"]
            prtitle = node["title"].strip()
            prurl = node["url"]
            prdraft = node["isDraft"]
            pkgs = set()
            for cnode in node["commits"]["nodes"]:
                msg = cnode["commit"]["message"]
                ml = msg.split(":")
                if len(ml) < 2:
                    continue
                pkgs.add(ml[0])
            prs.append((prnum, prtitle, prurl, prdraft, sorted(pkgs)))
        if not pinfo["hasNextPage"]:
            break
        cursor = pinfo["endCursor"]
        batchn += 1

    # build a per-package map
    prmap = {}

    for pr in prs:
        for prc in pr[4]:
            if prc in prmap:
                pra = prmap[prc]
            else:
                pra = []
                prmap[prc] = pra
            pra.append(pr)

    return prmap


vers = pathlib.Path(sys.argv[1]).read_text()
verlist = json.loads(vers)

outfile = open(sys.argv[2], "w")

pr_map = fetch_prs()

# filter out only stuff that has either vers or errors
filtvers = []

for ver in verlist:
    if not ver[2] and not ver[3]:
        continue
    filtvers.append(ver)

filtvers.sort(key=lambda k: k[0])

print("generating document...")

outfile.write("""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>cports updates</title>
<meta property="og:title" content="cports updates">
<style type="text/css">
  html {
    background-color: #fafafa;
  }
  body {
    margin: 0;
    padding: 0;
    width: 100%;
    line-height: 1.2;
    font-family: sans-serif;
    font-size: 12pt;
    background-color: #fafafa;
    color: #333333;
  }
  #container {
    padding: 0px 16px;
  }
  table {
    width: 100%;
    border: 0px;
    border-bottom: 1px solid #eaeaea;
    border-collapse: collapse;
  }
  th {
    position: sticky;
    top: 0px;
    background-color: #eaeaea;
  }
  td {
    border: 0px;
    border-collapse: collapse;
  }
  th, td {
    padding: 4px;
    padding-left: 8px;
    padding-right: 8px;
  }
  .firstcol {
    width: 30%;
    border-left: 0px;
  }
  .lastcol {
    width: 30%;
    border-right: 0px;
  }
  .verlist {
    border-left: 1px solid #eaeaea;
    border-right: 1px solid #eaeaea;
    display: flex;
  }
  tr:nth-child(odd) {
    background-color: #eaeaea;
  }
  ul {
    padding: 0px;
    padding-left: 16px;
    padding-right: 16px;
  }
  a {
    text-decoration: none;
  }
  .link {
    padding-left: 2px;
    padding-right: 2px;
  }
  .version::before {
    padding-left: 4px;
    padding-right: 4px;
    content: "→";
  }
  .icon_pakige::before {
    margin-left: 2px;
    margin-right: 2px;
    content: "📦";
  }
  .icon_pr_open::before {
    margin-left: 2px;
    margin-right: 2px;
    content: "🟢";
  }
  .icon_pr_draft::before {
    margin-left: 2px;
    margin-right: 2px;
    content: "🟡";
  }
  .icon_copy::before {
    margin-left: 2px;
    margin-right: 2px;
    content: "📋";
  }
  .copybutton {
    margin-left: auto;
    margin-right: 0;
  }
</style>
</head>
<body>
<div id="container">\n""")

outfile.write("<h1>cports updates</h1>\n")

# informational
outfile.write(f"<p>Generated on {datetime.datetime.now().strftime('%c')}.</p>\n")
outfile.write(f"<h2>{len(filtvers)} updates available</h2>\n")


def gen_table(title, vers):
    if not vers:
        return

    outfile.write(f"<h3>{title} ({len(vers)})</h3>\n")

    vtitle = "Versions"
    if title == "Errors":
        vtitle = title

    outfile.write("<table>\n")
    outfile.write(
        f'<tr><th class="firstcol">Package</th><th>{vtitle}</th><th class="lastcol">Links</th></tr>\n'
    )

    for pn, pv, nvs, errs in vers:
        pnl = pn.split("/")
        outfile.write("<tr>\n")
        outfile.write(
            f'  <td class="firstcol"><a href="https://github.com/chimera-linux/cports/blob/master/{pn}/template.py" title="Go to template">{pn}</a></td>\n'
        )
        outfile.write('  <td class="verlist">\n')
        if errs:
            outfile.write("    <ul>\n")
            for url, errv in errs:
                outfile.write(f"      <li>{url} {errv}</li>\n")
            outfile.write("    </ul>\n")
        elif len(nvs) > 1:
            outfile.write("    <details>\n")
            outfile.write(
                f'        <summary><span>{pv}</span><span class="version">{nvs[-1]}</span></summary>\n'
            )
            outfile.write(f"        {', '.join(nvs)}\n")
            outfile.write("    </details>\n")
        else:
            outfile.write(
                f'    <span>{pv}</span><span class="version">{nvs[-1]}</span>\n'
            )
        if not errs:
            outfile.write(
                f'  <button class="copybutton" onclick="navigator.clipboard.writeText(\'{nvs[-1]}\')" title="Copy the most recent version"><span class="icon_copy"></span></button>\n'
            )
        outfile.write("  </td>\n")
        outfile.write('  <td class="lastcol">\n')
        outfile.write(
            f'    <span class="link"><a href="https://pkgs.chimera-linux.org/package/current/{pnl[0]}/x86_64/{pnl[1]}" title="View package information"><span class="icon_pakige"></span></a></span>\n'
        )
        for prnum, prname, prurl, prdraft, prpkgs in pr_map.get(pn, []):
            outfile.write(
                f'    <span class="link"><a href="{prurl}"><span class="icon_pr_{"draft" if prdraft else "open"}" title="View pull request">{prname}{" [draft]" if prdraft else ""}</span></a></span>\n'
            )
        outfile.write("  </td>\n")

    outfile.write("</table>\n")


# filter the packages into update categories

patch_upds = []
min_upds = []
maj_upds = []
misc_upds = []
err_upds = []

# filter the versions by update type
# they are already sorted so the output arrays will be sorted too
for ver in filtvers:
    # errors go in a separate table
    if ver[3]:
        err_upds.append(ver)
        continue
    # take the current ver and the newest update, split them
    cv = ver[1].split(".")
    nv = ver[2][-1].split(".")
    # if one is not semver-like, place in misc updates
    if len(cv) < 2 or len(nv) < 2:
        misc_upds.append(ver)
        continue
    # all numbers must be integers
    try:
        for v in cv + nv:
            int(v)
    except ValueError:
        # else it goes in misc too
        misc_upds.append(ver)
        continue
    # date version or whatever
    if int(nv[0]) >= 1000:
        misc_upds.append(ver)
        continue
    # major updates
    if cv[0] != nv[0]:
        maj_upds.append(ver)
        continue
    # minor updates
    if cv[1] != nv[1]:
        min_upds.append(ver)
        continue
    # patch updates
    patch_upds.append(ver)

gen_table("Major semver updates", maj_upds)
gen_table("Minor semver updates", min_upds)
gen_table("Patch updates", patch_upds)
gen_table("Other updates", misc_upds)
gen_table("Errors", err_upds)

outfile.write("</div>\n</body>\n</html>\n")

outfile.close()
