"""The tests of Ouroboros's own code. Importing the package clears git's variables that name a repository
(common.GIT_LOCATIONS), which git sets as it runs a hook: the tests run git in scratch repositories, where those
variables would make git act on the repository whose hook runs them."""

import os

from ouroboros import common

for name in common.GIT_LOCATIONS:
    os.environ.pop(name, None)
