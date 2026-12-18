"""python -m megumi_benchmark validate|run|resume|report|verify PLAN [--output DIR]"""
import argparse
from .runner import compile_plan, run

def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('command', choices=['validate','run','resume','report','verify'])
    cli.add_argument('plan')
    cli.add_argument('--output')
    args = cli.parse_args()
    if args.command=='validate':
        _,m = compile_plan(args.plan)
        print('valid',m['count'],m['digest'])
    else:
        if not args.output:
            if args.command != 'run':
                cli.error('--output required for existing runs')
            from megumi_run_tools import new_run
            args.output=new_run('benchmark')/'artifacts'
            print(args.output)
        print('completed',run(args.plan,args.output,mode=args.command))

if __name__=='__main__':
    main()
