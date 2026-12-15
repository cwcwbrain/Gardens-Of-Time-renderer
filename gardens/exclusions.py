"""Exact, instance-scoped manual exclusions for a single snapshot."""
import re


class Selection:
    def __init__(self, values):
        self.paths = set()
        self.inventory = {}
        for value in values:
            if not re.fullmatch(r'[0-9]+(?:/[0-9]+)*', value):
                raise ValueError(f'Expected an object ID or nested path, got {value!r}')
            self.paths.add(tuple(map(int, value.split('/'))))

    def record(self, path, name, depth, kind):
        self.inventory[path] = dict(id='/'.join(map(str,path)), name=name, depth=depth, kind=kind)
        return path in self.paths

    def selected(self):
        missing = self.paths.difference(self.inventory)
        if missing:
            ids = [('/'.join(map(str,path))) for path in sorted(missing)]
            raise ValueError('Unknown, inactive or already hidden by an excluded parent: '+', '.join(ids))
        return [self.inventory[path] for path in sorted(self.paths)]
