The tree data must be stored in a child-parent relationship. A column named **levels** will be added to the table (root nodes will have number 1). Additionally a column named **root** will be added, containing the ID of the root item.

Sample input 
-------------------

categoryId | categoryParentId	| title
--- | --- | --- 
1 |	0 | foo
2 | 1 | bar
3 | 1 | baz
4 | 2 | buzz


Sample output
-------------------

categoryId | categoryParentId | title | levels | root
--- | --- | --- | --- | --- |
1 |	0 | foo | 1 | 1 |
2 | 1 | bar | 2 | 1 |
3 | 1 | baz | 2 | 1 |
4 | 2 | buzz | 3 | 1 |
