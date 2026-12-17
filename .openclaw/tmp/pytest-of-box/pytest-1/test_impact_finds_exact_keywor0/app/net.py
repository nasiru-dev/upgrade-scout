import urllib3 as u3
from urllib3.util.retry import Retry as R
a = R(total=1,
      method_whitelist={'GET'})
b = u3.util.Retry(method_whitelist=None)
c = R(allowed_methods={'GET'})
# method_whitelist mentioned in a comment only
