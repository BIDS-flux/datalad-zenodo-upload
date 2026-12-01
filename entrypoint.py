#!/usr/bin/env python3

# NOTE: If you are using an alpine docker image
# such as pyaction-lite, the -S option above won't
# work. The above line works fine on other linux distributions
# such as debian, etc, so the above line will work fine
# if you use pyaction:4.0.0 or higher as your base docker image.

import sys
import os
import json
import datalad.api as dlad
from datalad.config import ConfigManager
from zenodo_client import Zenodo, Creator, Metadata, ensure_zenodo
import argparse
import shutil
import tempfile
import pathlib
import logging
from typing import List, Optional


def parse_args() -> dict:
    parser = argparse.ArgumentParser(
        formatter_class=argparse.RawTextHelpFormatter,
        description="index a datalad dataset on Zenodo",
    )
    parser.add_argument(
        "--metadata-filename",
        help="file to use to set deposition metadata",
        default=".zenodo.json",
    )
    parser.add_argument(
        "--archive-name",
        help="name of the zip file to upload",
        default= (os.environ.get("GITHUB_REPOSITORY").split('/')[-1] + '-' +
        os.environ.get("GITHUB_REF_NAME", "release").replace(os.sep, "-")),
    )
    parser.add_argument(
        "--archive-format",
        choices=["tar", "gztar", "bztar", "xztar", "zstdtar"],
        default="gztar",
        help="archive format to upload the dataset, note that some formats might not support symlinks",
    )
    parser.add_argument(
        "--additional-subdatasets",
        default=None,
        nargs="+",
        help="include subdatasets beyond the recursion depth",
    )
    parser.add_argument(
        "--recursion-limit",
        type=int,
        help="recursion depth of the dataset that we want to release",
    )
    parser.add_argument(
        "--sandbox",
        action=argparse.BooleanOptionalAction,
        help="use sandbox zenodo API",
    )
    args, unknown = parser.parse_known_args()
    return args


def get_dataset(
    top_dir_name: str,
    recursion_limit: int = 0,
    additional_subdatasets: Optional[List[str]] = None,
) -> pathlib.Path:

    username_token = ""
    if "GIT_TOKEN" in os.environ:
        username_token = f"{os.environ['GIT_TOKEN']}@"
    url = f"https://{username_token}github.com/{os.environ['GITHUB_REPOSITORY']}.git"
    tmp_dir = pathlib.Path(tempfile.mkdtemp()) / top_dir_name
    ds = dlad.install(
        source=url, path=tmp_dir, recursive=True, recursion_limit=recursion_limit
    )
    if additional_subdatasets:
        ds.get(additional_subdatasets, get_data=False)
    logging.info("dataset installed recursively")
    return ds


def workspace_metadata_path() -> Optional[pathlib.Path]:
    """Metadata file requested through the `metadata_file` action input.

    GitHub passes Docker-action inputs as INPUT_<NAME> environment variables and
    mounts the job workspace at $GITHUB_WORKSPACE. Returns None when the input is
    unset, in which case the metadata is read from the released dataset.
    """
    ws_file = os.environ.get("INPUT_METADATA_FILE", "").strip()
    if not ws_file:
        return None
    return pathlib.Path(os.environ.get("GITHUB_WORKSPACE", ".")) / ws_file


def resolve_metadata_path(
    ds_path: pathlib.Path, metadata_filename: str
) -> pathlib.Path:
    return workspace_metadata_path() or (ds_path / metadata_filename)


def datalad_zenodo_upload(
    ds: dlad.Dataset,
    metadata_path: pathlib.Path,
    archive_name: str,
    archive_format: str,
#    zenodo_api_token: str,
    sandbox: bool = False,
) -> (str, str, str):
    with tempfile.TemporaryDirectory() as tmp_dir:
        archive_bname = os.path.join(tmp_dir, archive_name)
        archive_path = shutil.make_archive(archive_bname, archive_format, str(ds.pathobj.parent), ds.pathobj.parts[-1])
        logging.info("archive created")
        with open(metadata_path) as fd:
            meta_json = fd.read()
        metadata = Metadata.model_validate_json(meta_json)
        res = ensure_zenodo(
            key=os.environ["GITHUB_REPOSITORY"],
            data=metadata,
            paths=[archive_path],
            sandbox=sandbox,
        )
        res_json = res.json()
        logging.info("uploaded to zenodo")
    return res_json["doi"], res_json["doi_url"], res_json['files'][0]['links']['download']


def setup_git(
        username=os.environ.get('GIT_USERNAME'),
        email=os.environ.get('GIT_EMAIL'),
    ):

    config = ConfigManager()
    if username and email:
        config.set('user.name', username, scope='global')
        config.set('user.email', email, scope='global')

if __name__ == "__main__":
    args = parse_args()
    setup_git()
    ws_metadata = workspace_metadata_path()
    if ws_metadata is not None and not ws_metadata.is_file():
        # fail before the (potentially long) recursive clone
        sys.exit(f"metadata_file not found in workspace: {ws_metadata}")
    ds = get_dataset(
        top_dir_name=args.archive_name,
        recursion_limit=args.recursion_limit,
        additional_subdatasets=args.additional_subdatasets)
    doi, zenodo_url, archive_url = datalad_zenodo_upload(
        ds,
        resolve_metadata_path(ds.pathobj, args.metadata_filename),
        args.archive_name,
        sandbox=args.sandbox,
        archive_format=args.archive_format,
    )
    if "GITHUB_OUTPUT" in os.environ :
        with open(os.environ["GITHUB_OUTPUT"], "a") as f :
            print("{0}={1}".format("doi", doi), file=f)
            print("{0}={1}".format("zenodo_url", zenodo_url), file=f)
            print("{0}={1}".format("archive_url", archive_url), file=f)
