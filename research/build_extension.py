"""Build a separate research derivative; historical upstream files stay intact."""
import difflib
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
source=ROOT/'vendor/scalesim_v3/scalesim/memory/read_buffer.py'
text=source.read_text()
updated=text.replace('("original", "line_xor")', '("original", "line_xor", "lowbits", "lowbits_xor")')
needle='                  assert bank_id < self.num_bank'
addition='''                  if self.bank_mapping in ("lowbits", "lowbits_xor"):
                      bank_id = column_addr % self.num_bank
                      if self.bank_mapping == "lowbits_xor":
                          bank_id ^= int(line_addr) & (self.num_bank - 1)
'''
assert text.count(needle)==1
updated=updated.replace(needle,addition+needle)
folder=ROOT/'research/upstream_extension';folder.mkdir(exist_ok=True)
(folder/'read_buffer.py').write_text(updated, encoding='utf-8', newline='\n')
(folder/'research.patch').write_text(''.join(difflib.unified_diff(text.splitlines(True),updated.splitlines(True),fromfile='local-0.3.0/read_buffer.py',tofile='research-0.4.0/read_buffer.py')))
