"""Provision or run the offline MiniLM encoder in a separate Python runtime."""

import argparse
import json
import sys

from fastembed import TextEmbedding


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache",required=True)
    parser.add_argument("--prepare",action="store_true",help="Download the free model once")
    args=parser.parse_args()
    model=TextEmbedding(model_name="sentence-transformers/all-MiniLM-L6-v2",cache_dir=args.cache,
                        local_files_only=not args.prepare,threads=2)
    if args.prepare:
        print("Local model cache prepared.")
        return
    texts=json.load(sys.stdin)
    vectors=[vector.tolist() for vector in model.embed(texts,batch_size=16)]
    print(json.dumps(vectors,allow_nan=False))


if __name__=="__main__":
    main()
