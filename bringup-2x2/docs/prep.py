import sys, re
s = open(sys.argv[1]).read()
s = re.sub(r'^# .*\n\n', '', s, count=1)                 # title comes from metadata
s = s.replace("<details>\n<summary>Answers</summary>\n", "## Answers\n")
s = s.replace("\n</details>\n", "")
s = s.replace("\u2713", "\\ok{}")
s = s.replace("\u226b", "$\\gg$")
open(sys.argv[2], 'w').write(s)
