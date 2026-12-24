You can drop two of the five judges. aster-large, birch-large and cedar-large together are right on 93.7% of the items they weren't picked on, and so is the majority vote of all five (difference 0.0 points, 95% interval 1.3 behind to 1.4 ahead). That saves two of every five judge calls.

One judge alone wouldn't do. The best single judge is right on 86.9%, which is 6.8 points behind the full panel (95% interval 4.8 to 8.9).

The reason is that five judges don't give you five opinions here. They are worth about 2.8 independent votes (95% interval 2.4 to 3.2), because they are marked wrong on the same items:

- aster-large and aster-mini are close to copies. When aster-large is wrong, aster-mini is wrong too 83.1% of the time, though it's only wrong on 12.5% of all items. One of the two is enough.
- On 13 items, all five judges agree on a label the human didn't give. With unrelated mistakes that would happen on less than one. Either the judges share a blind spot or the human label is wrong, and this file can't tell which. If wrong labels were behind all of the remaining overlap, about 20 of your 600 human labels (3.4%) would be wrong, and the panel would be worth about 3.9 votes.

So those 13 items need a second look by a person. I haven't tried to settle them, because I'm a language model like the judges and could share their blind spot. relabel.csv is ready for it: the 13 items mixed with 13 others in random order, with an empty label column. Add the text of each answer, which isn't in your file, and give it to someone who didn't label these the first time. Don't tell them why these were picked. When it's filled in, send it back and I'll run the check again.

Next steps: use the three judges from now on, and keep the 600 labeled items to test any new judge the same way. If you want a stronger panel, add a judge from another family or with another prompt, and check that the number of independent votes goes up. Until then, don't report "all judges agree" as strong evidence.
