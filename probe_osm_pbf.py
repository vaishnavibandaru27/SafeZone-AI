"""Read-only OSM PBF format probe; standard library only."""
import argparse
import io
import struct
import zlib
from pathlib import Path

MAX_BLOB = 32 * 1024 * 1024

def varint(data, i):
    value = 0
    for shift in range(0, 70, 7):
        if i >= len(data):
            raise ValueError('Truncated varint')
        b = data[i]; i += 1
        value |= (b & 127) << shift
        if b < 128:
            return value, i
    raise ValueError('Invalid varint')

def fields(data):
    i = 0
    while i < len(data):
        tag, i = varint(data, i)
        number, wire = tag >> 3, tag & 7
        if not number:
            raise ValueError('Invalid field number')
        if wire == 0:
            value, i = varint(data, i)
        elif wire in (1, 2, 5):
            if wire == 2:
                size, i = varint(data, i)
            else:
                size = 8 if wire == 1 else 4
            if size > len(data) - i:
                raise ValueError('Truncated field')
            value = data[i:i+size]; i += size
        else:
            raise ValueError(f'Unsupported wire type: {wire}')
        yield number, value

def exact(stream, size):
    data = stream.read(size)
    if len(data) != size:
        raise ValueError('Truncated PBF block')
    return data

def blocks(stream):
    while True:
        prefix = stream.read(4)
        if not prefix:
            return
        size = struct.unpack('>I', prefix)[0]
        if not 0 < size < 65536:
            raise ValueError('Invalid BlobHeader length')
        header = dict(fields(exact(stream, size)))
        size = header[3]
        if not 0 < size <= MAX_BLOB:
            raise ValueError('Invalid Blob size')
        blob = dict(fields(exact(stream, size)))
        if 1 in blob:
            payload, codec = blob[1], 'raw'
        elif 3 in blob:
            expected = blob.get(2)
            if not isinstance(expected, int) or not 0 < expected < MAX_BLOB:
                raise ValueError('Invalid raw_size')
            dec = zlib.decompressobj()
            payload = dec.decompress(blob[3], expected+1)
            if len(payload) != expected or not dec.eof or dec.unused_data or dec.unconsumed_tail:
                raise ValueError('Invalid compressed payload')
            codec = 'zlib'
        else:
            raise ValueError('Unsupported PBF compression')
        yield header[1].decode('ascii'), payload, codec

def probe(stream):
    iterator = blocks(stream)
    kind, payload, codec = next(iterator)
    if kind != 'OSMHeader':
        raise ValueError('Missing OSMHeader')
    required = [v.decode('utf-8') for k,v in fields(payload) if k == 4]
    print('Required features:', ', '.join(required))
    count = 0
    for kind, payload, codec in iterator:
        if kind != 'OSMData':
            continue
        groups = [v for k,v in fields(payload) if k == 2]
        if not groups:
            raise ValueError('No PrimitiveGroup in OSMData')
        count += 1
        print(f'OSMData block {count}: {codec}, {len(payload)} decoded bytes, {len(groups)} primitive groups')
        if count == 3:
            break
    if count != 3:
        raise ValueError('Fewer than 3 data blocks')
    print('PBF PROBE PASSED (first three data blocks only)')

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('file', type=Path, nargs='?', default=Path('datasets/infrastructure/raw/southern-zone-261127.osm.pbf'))
    args = parser.parse_args()
    print('File:', args.file.resolve())
    print('Bytes:', args.file.stat().st_size)
    with args.file.open('rb') as stream:
        probe(stream)
