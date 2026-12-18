"""Optional paid regeneration in a fresh external directory with hop.jsonl and DEEPSEEK_API_KEY."""
import sys,runpy
import reproduce  # bind sibling before loading the search dataset helper
if __name__=='__main__':
    if len(sys.argv)!=3 or sys.argv[1] not in ('probe','cal','test') or sys.argv[2]!='--live':
        sys.exit('Usage: python live.py probe|cal|test --live')
    runpy.run_module('atoms',run_name='__main__')
