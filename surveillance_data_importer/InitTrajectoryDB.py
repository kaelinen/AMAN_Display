"""Initialize an empty historical trajectory database schema."""
import argparse
from TrajectoryDatabase import TrajectoryDatabase
p=argparse.ArgumentParser()
p.add_argument('--db', default='lszh_trajectories.sqlite')
a=p.parse_args()
db=TrajectoryDatabase(a.db)
db.close()
print('Database initialized:', a.db)
