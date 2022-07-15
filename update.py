#!/usr/bin/python3

import os
import io
import re
import json
import glob
import gzip
import time
import pathlib
import subprocess
import lxml.html
import urllib.request
import robust_layer

class Main:

    def run():
        # get mirrors plugin storage-file directory
        dstDir = "/var/lib/mirrors/mirrors-plugin-sony-select/storage-file"
        if not os.path.exists(dstDir):
            dstDir = "/var/cache/mirrors/mirrors-plugin-sony-select/storage-file"
            if not os.path.exists(dstDir):
                raise Exception("no sony-select mirror directory found")

        # get candidate directory list
        candidateDirList = []
        for tdir in Util.getFileList(".", "d"):
            hasFile = len(Util.getFileList(os.path.join(".", tdir), "f", 1)) > 0
            hasDir = len(Util.getFileList(os.path.join(".", tdir), "d", 1)) > 0
            if hasFile and hasDir:
                raise Exception("Invalid directory \"%s\", it has both file and directory in it")
            if not hasFile and not hasDir:
                raise Exception("Invalid directory \"%s\", it has nothing in it")
            if hasDir and not hasFile:
                continue
            if hasFile and not hasDir:
                candidateDirList.append(tdir)
                continue
            assert False

        # get sha list
        shaDictFile = os.path.join(dstDir, ".sha")
        shaDict = dict()
        if os.path.exists(shaDictFile):
            with open(shaDictFile) as f:
                json.load(f)
        else:
            for fn in Util.getFileList(dstDir, "f"):
                shaDict[fn] = Util.shaFile(os.path.join(dstDir, fn))
            with open(shaDictFile, "w") as f:
                json.dump(shaDict, f)

        # process
        for tdir in candidateDirList:
            basename = os.path.basename(tdir)
            dstFullfn = os.path.join(dstDir, basename)
            if os.path.exists(dstFullfn):
                if not Util.compareDir(tdir, dstFullfn):
                    raise Exception("Directory \"%s\" and \"%s\" contain different content, needs manual intervention" % (tdir, dstFullfn))
                shutil.rmtree(tdir)
                print("Processed \"%s\" -> \"%s\"" % (tdir, dstFullfn))
            else:
                for fn in os.listdir(tdir):
                    fullfn = os.path.join(tdir, fn)
                    sha = Util.shaFile()
                    for k, v in shaDict.items():
                        if sha == v:
                            raise Exception("File \"%s\" and \"%s\" are same, needs manual intervention" % (fullfn, os.path.join(dstDir, k)))


def Util:

    @staticmethod
    def shaFile(fullfn):
        h = hashlib.sha1()
        with open(fullfn, "rb") as f1:
            buf = f1.read(4096)
            while buf != b'':
                h.update(hashlib.sha1(buf).digest())
                buf = f1.read(4096)
        return h.hexdigest()

    @staticmethod
    def compareDir(dir1, dir2):
        ret = filecmp.dircmp(dir1, dir2)
        if len(ret.left_only) > 0 or len(ret.right_only) > 0:
            return False
        if len(ret.common_funny) > 0 or len(ret.diff_files) > 0 or len(ret.funny_files) > 0:
            return False

        ret = filecmp.cmpfiles(dir1, dir2, ret.common, shallow=False)
        if len(ret.mismatch) > 0 or len(ret.errors) > 0:
            return False

        return True

    @staticmethod
    def getFileList(dirName, typeList, level=None):
        """typeList is a string, value range is "d,f,l,a"
           returns basename"""

        ret = []
        for fbasename in os.listdir(dirName):
            fname = os.path.join(dirName, fbasename)

            if os.path.isdir(fname) and (level is None or level - 1 > 0):
                for i in FmUtil.getFileList(fname, level - 1 if level is not None else None, typeList):
                    ret.append(os.path.join(fbasename, i))
                continue

            appended = False
            if not appended and ("a" in typeList or "d" in typeList) and os.path.isdir(fname):         # directory
                ret.append(fbasename)
            if not appended and ("a" in typeList or "f" in typeList) and os.path.isfile(fname):        # file
                ret.append(fbasename)
            if not appended and ("a" in typeList or "l" in typeList) and os.path.islink(fname):        # soft-link
                ret.append(fbasename)

        return ret

    @staticmethod
    def countChar(s, c):
        ret = 0
        for i in s:
            if i == c:
                ret += 1
        return ret

    @staticmethod
    def getNewestVersionFromHyperlinks(myName, url, pattern):
        ver = None
        href = None
        root = util.fetchAndParseHtmlPage(myName, url)
        for atag in root.xpath(".//a"):
            if atag.text is None:
                # it's really strange that a.text can be None
                continue
            m = re.fullmatch(pattern, atag.text.strip())
            if m is not None:
                if ver is None or util.compareVersion(ver, m.group(1)) < 0:
                    ver = m.group(1)
                    href = atag.get("href")
        return (ver, href)

    @staticmethod
    def fetchJsonData(myName, url):
        while True:
            try:
                with urllib.request.urlopen(url, timeout=robust_layer.TIMEOUT) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except OSError as e:
                print("%s: Failed to acces %s, %s" % (myName, url, e))
                time.sleep(robust_layer.RETRY_WAIT)

    @staticmethod
    def fetchHtmlBinaryData(myName, url):
        while True:
            try:
                with urllib.request.urlopen(url, timeout=robust_layer.TIMEOUT) as resp:
                    return resp.read()
            except OSError as e:
                print("%s: Failed to acces %s, %s" % (myName, url, e))
                time.sleep(robust_layer.RETRY_WAIT)

    @staticmethod
    def fetchAndParseHtmlPage(myName, url):
        while True:
            try:
                with urllib.request.urlopen(url, timeout=robust_layer.TIMEOUT) as resp:
                    if resp.info().get('Content-Encoding') is None:
                        fakef = resp
                    elif resp.info().get('Content-Encoding') == 'gzip':
                        fakef = io.BytesIO(resp.read())
                        fakef = gzip.GzipFile(fileobj=fakef)
                    else:
                        assert False
                    return lxml.html.parse(fakef)
            except OSError as e:
                print("%s: Failed to acces %s, %s" % (myName, url, e))
                time.sleep(robust_layer.RETRY_WAIT)

    @staticmethod
    def renameTo(targetFile):
        bFound = False
        for fullfn in glob.glob(os.path.join(os.path.dirname(targetFile), "*.bbki")):
            bFound = True
            if fullfn != targetFile:
                os.rename(fullfn, targetFile)
                return True
        assert bFound
        return False

    @staticmethod
    def cmdCallTestSuccess(cmd, *kargs):
        ret = subprocess.run([cmd] + list(kargs),
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             universal_newlines=True)
        if ret.returncode > 128:
            time.sleep(1.0)
        return (ret.returncode == 0)

    @staticmethod
    def sed(fn, pattern, repl):
        buf = pathlib.Path(fn).read_text()
        buf = re.sub(pattern, repl, buf)
        with open(fn, "w") as f:
            f.write(buf)

    @staticmethod
    def compareVersion(verstr1, verstr2):
        """eg: 3.9.11-gentoo-r1 or 3.10.7-gentoo"""

        partList1 = verstr1.split("-")
        partList2 = verstr2.split("-")

        verList1 = partList1[0].split(".")
        verList2 = partList2[0].split(".")

        if len(verList1) == 4:
            ver1 = int(verList1[0]) * 1000000 + int(verList1[1]) * 10000 + int(verList1[2]) * 100 + int(verList1[3])
        elif len(verList1) == 3:
            ver1 = int(verList1[0]) * 1000000 + int(verList1[1]) * 10000 + int(verList1[2]) * 100
        elif len(verList1) == 2:
            ver1 = int(verList1[0]) * 1000000 + int(verList1[1]) * 10000
        elif len(verList1) == 1:
            ver1 = int(verList1[0]) * 1000000
        else:
            assert False

        if len(verList2) == 4:
            ver2 = int(verList2[0]) * 1000000 + int(verList2[1]) * 10000 + int(verList2[2]) * 100 + int(verList2[3])
        elif len(verList2) == 3:
            ver2 = int(verList2[0]) * 1000000 + int(verList2[1]) * 10000 + int(verList2[2]) * 100
        elif len(verList2) == 2:
            ver2 = int(verList2[0]) * 1000000 + int(verList2[1]) * 10000
        elif len(verList2) == 1:
            ver2 = int(verList2[0]) * 1000000
        else:
            assert False

        if ver1 > ver2:
            return 1
        elif ver1 < ver2:
            return -1

        if len(partList1) >= 2 and len(partList2) == 1:
            return 1
        elif len(partList1) == 1 and len(partList2) >= 2:
            return -1

        p1 = "-".join(partList1[1:])
        p2 = "-".join(partList2[1:])
        if p1 > p2:
            return 1
        elif p1 < p2:
            return -1

        return 0


if __name__ == "__main__":
    update()
